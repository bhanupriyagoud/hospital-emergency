"""Reproducible 50-client / 1,000-request live load test against FastAPI + PostgreSQL 18.

Creates isolated `LDT_<tag>` synthetic records, fires 1,000 mixed read & write requests
across 50 concurrent client threads against the running backend (`http://127.0.0.1:8000`),
reports exact p50 / p95 / p99 latencies, throughput, HTTP status distribution & DB errors,
then cleans up ALL `LDT_*` records cleanly.

Acceptance target: p95 latency < 750 ms.

Usage (from backend/):
    .\\.venv\\Scripts\\python.exe scripts\\load_test.py --clients 50 --requests 1000
"""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import math
from pathlib import Path
import random
import sys
import threading
import time
import uuid

import httpx

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import delete  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    Bed,
    Department,
    Encounter,
    OperationalActivity,
    OutboxEvent,
    Patient,
    PriorityChangeRecord,
    User,
)
from app.models.enums import (  # noqa: E402
    BedStatus,
    CaseStatus,
    Gender,
    HospitalRole,
    PriorityLevel,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)

BASE_URL = "http://127.0.0.1:8000/api/v1"
TEST_PASS = "LoadTest!1234"


def percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    rank = (len(sorted_values) - 1) * (pct / 100.0)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return sorted_values[lo]
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (rank - lo)


def run_load_test(clients: int, total_requests: int, base_url: str) -> int:
    tag = uuid.uuid4().hex[:6].upper()
    dept_name = f"LDT_ED_{tag}"
    email = f"ldt.coord.{tag.lower()}@hospital.local"
    now = datetime.now(timezone.utc)

    user_id = None
    dept_id = None
    bed_ids: list[uuid.UUID] = []
    pat_ids: list[uuid.UUID] = []
    enc_ids: list[uuid.UUID] = []

    with SessionLocal() as db:
        u = User(
            staff_code=f"LDT-USR-{tag}",
            username=f"ldt_{tag.lower()}",
            email=email,
            full_name="Load Test Coordinator",
            role=HospitalRole.EMERGENCY_COORDINATOR,
            department=dept_name,
            approval_status=StaffApprovalStatus.APPROVED,
            availability_status=StaffAvailabilityStatus.ON_DUTY,
            password_hash=hash_password(TEST_PASS),
            is_active=True,
        )
        d = Department(
            code=f"LD{tag[:4]}",
            name=dept_name,
            total_beds=5,
            occupied_beds=0,
            is_synthetic_seed=True,
        )
        db.add_all([u, d])
        db.flush()
        for i in range(5):
            b = Bed(
                bed_code=f"LDT-B{i}-{tag}",
                department=dept_name,
                department_id=d.id,
                bed_category="Emergency",
                bed_type="ED",
                floor_or_ward="LoadTest",
                status=BedStatus.AVAILABLE,
                is_synthetic_seed=True,
            )
            db.add(b)
            db.flush()
            bed_ids.append(b.id)
        for i in range(10):
            p = Patient(
                patient_code=f"LDT-P{i}-{tag}",
                full_name=f"LDT Patient {i}",
                age=30 + i,
                gender=Gender.OTHER,
                contact_number="9876543210",
                address="Load Test Lane",
                registered_at=now,
                is_synthetic_seed=True,
            )
            db.add(p)
            db.flush()
            e = Encounter(
                encounter_code=f"LDT-E{i}-{tag}",
                patient_id=p.id,
                department=dept_name,
                department_id=d.id,
                arrived_at=now,
                status=CaseStatus.TRIAGED,
                triage_priority=PriorityLevel.P2 if i % 2 == 0 else PriorityLevel.P3,
                version=1,
                is_synthetic_seed=True,
            )
            db.add(e)
            db.flush()
            pat_ids.append(p.id)
            enc_ids.append(e.id)
        db.commit()
        user_id = u.id
        dept_id = d.id

    latencies_ms: list[float] = []
    status_counts: Counter[str] = Counter()
    op_counts: Counter[str] = Counter()
    db_errors = 0
    results_lock = threading.Lock()
    task_index = 0
    index_lock = threading.Lock()

    try:
        # Obtain one valid session cookie token per run for realistic authenticated load
        with httpx.Client(base_url=base_url, timeout=15.0) as auth_client:
            login_res = auth_client.post(
                "/auth/login",
                json={"identifier": email, "password": TEST_PASS, "remember_me": False},
            )
            if login_res.status_code != 200:
                print(f"FATAL: Login failed ({login_res.status_code}): {login_res.text}")
                return 2
            cookies = dict(auth_client.cookies)

        def worker(worker_id: int) -> None:
            nonlocal task_index, db_errors
            rng = random.Random(worker_id + 42)
            with httpx.Client(base_url=base_url, cookies=cookies, timeout=15.0) as client:
                while True:
                    with index_lock:
                        if task_index >= total_requests:
                            break
                        req_no = task_index
                        task_index += 1

                    # Mixed workload:
                    # 30% dashboard summary, 25% encounter/patient reads,
                    # 20% waiting-list reads, 15% snapshot reads, 10% write updates (OCC versioned)
                    roll = req_no % 20
                    t0 = time.perf_counter()
                    op = "dashboard"
                    try:
                        if roll < 6:
                            op = "GET /dashboard/summary"
                            resp = client.get("/dashboard/summary")
                        elif roll < 11:
                            op = "GET /encounters"
                            resp = client.get("/encounters")
                        elif roll < 15:
                            op = "GET /beds/waiting-list"
                            resp = client.get("/beds/waiting-list")
                        elif roll < 18:
                            op = "GET /events/snapshot"
                            resp = client.get("/events/snapshot")
                        else:
                            # Write operation: fetch latest version then PATCH chief_complaint
                            op = "PATCH /encounters/{id}"
                            target_id = str(enc_ids[rng.randrange(len(enc_ids))])
                            curr = client.get(f"/encounters/{target_id}")
                            if curr.status_code == 200:
                                ver = curr.json().get("version", 1)
                                resp = client.patch(
                                    f"/encounters/{target_id}",
                                    json={
                                        "version": ver,
                                        "chief_complaint": f"Load update #{req_no}",
                                    },
                                )
                            else:
                                resp = curr
                        elapsed = (time.perf_counter() - t0) * 1000.0
                        with results_lock:
                            latencies_ms.append(elapsed)
                            status_counts[str(resp.status_code)] += 1
                            op_counts[op] += 1
                            if resp.status_code >= 500:
                                db_errors += 1
                    except Exception as exc:
                        elapsed = (time.perf_counter() - t0) * 1000.0
                        with results_lock:
                            latencies_ms.append(elapsed)
                            status_counts[f"ERR:{type(exc).__name__}"] += 1
                            op_counts[op] += 1
                            db_errors += 1

        start_all = time.perf_counter()
        with ThreadPoolExecutor(max_workers=clients) as pool:
            list(pool.map(worker, range(clients)))
        total_sec = max(time.perf_counter() - start_all, 0.001)

        latencies_ms.sort()
        avg_ms = sum(latencies_ms) / len(latencies_ms) if latencies_ms else 0.0
        p50 = percentile(latencies_ms, 50)
        p95 = percentile(latencies_ms, 95)
        p99 = percentile(latencies_ms, 99)
        ok_count = status_counts.get("200", 0) + status_counts.get("201", 0)
        conflict_count = status_counts.get("409", 0)
        fail_5xx = sum(v for k, v in status_counts.items() if k.startswith("5") or k.startswith("ERR:"))
        throughput = len(latencies_ms) / total_sec

        print("=== MedCoord Load Test Report ===")
        print(f"Concurrent clients : {clients}")
        print(f"Total requests     : {len(latencies_ms)}")
        print(f"Total elapsed      : {total_sec:.2f} s")
        print(f"Throughput         : {throughput:.2f} req/s")
        print(f"Successful (2xx)   : {ok_count}")
        print(f"Expected OCC (409) : {conflict_count}")
        print(f"Errors (5xx/net)   : {fail_5xx}")
        print(f"DB / 5xx errors    : {db_errors}")
        print(f"HTTP distribution  : {dict(sorted(status_counts.items()))}")
        print(f"Workload mix       : {dict(sorted(op_counts.items()))}")
        print(f"Avg latency        : {avg_ms:.2f} ms")
        print(f"p50 latency        : {p50:.2f} ms")
        print(f"p95 latency        : {p95:.2f} ms (target < 750 ms)")
        print(f"p99 latency        : {p99:.2f} ms")
        print(f"TARGET RESULT      : {'PASS' if p95 < 750.0 and fail_5xx == 0 else 'FAIL'}")
        return 0 if (p95 < 750.0 and fail_5xx == 0) else 1
    finally:
        with SessionLocal() as db:
            if enc_ids:
                db.execute(delete(PriorityChangeRecord).where(PriorityChangeRecord.encounter_id.in_(enc_ids)))
                db.execute(delete(Encounter).where(Encounter.id.in_(enc_ids)))
            if pat_ids:
                db.execute(delete(Patient).where(Patient.id.in_(pat_ids)))
            if bed_ids:
                db.execute(delete(Bed).where(Bed.id.in_(bed_ids)))
            db.execute(delete(OutboxEvent).where(OutboxEvent.department == dept_name))
            db.execute(delete(OperationalActivity).where(OperationalActivity.summary.contains(tag)))
            if dept_id:
                db.execute(delete(Department).where(Department.id == dept_id))
            if user_id:
                db.execute(delete(User).where(User.id == user_id))
            db.commit()
        print(f"Cleaned up all LDT_* ({tag}) load-test records.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run MedCoord live load test.")
    parser.add_argument("--clients", type=int, default=50)
    parser.add_argument("--requests", type=int, default=1000)
    parser.add_argument("--base-url", type=str, default=BASE_URL)
    args = parser.parse_args()
    sys.exit(run_load_test(args.clients, args.requests, args.base_url))


if __name__ == "__main__":
    main()
