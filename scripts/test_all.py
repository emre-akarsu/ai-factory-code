#!/usr/bin/env python3
"""Run every local check at once: cases, tools, found data, gates, config, the documents-to-pack engine, the product shell,\nthe product under load and the whole workflow in a browser.

Jobs run in parallel as separate processes against one local server.
"""
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = pathlib.Path(__file__).resolve().parent.parent
PY = sys.executable
GOAL = "goals/ai-accountant-e2e"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    built = subprocess.run([PY, "apps/pack-review/build.py"], cwd=ROOT, capture_output=True, text=True)
    print(built.stdout.strip() or built.stderr.strip())
    port = free_port()
    server = subprocess.Popen([PY, "apps/pack-review/server.py", "--port", str(port)], cwd=ROOT, stdout=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}/"
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    demo = subprocess.run([PY, "apps/accountant/build_demo.py"], cwd=ROOT, capture_output=True, text=True)
    print(demo.stdout.strip() or demo.stderr.strip()[-300:])
    tmp = tempfile.mkdtemp()
    port2 = free_port()
    product = subprocess.Popen([PY, "apps/accountant/server.py", "--port", str(port2), "--db", os.path.join(tmp, "app.db"), "--requests-per-minute", "100000"],
                               cwd=ROOT, stdout=subprocess.DEVNULL, stderr=open(os.path.join(tmp, "server.log"), "w"))
    root = f"http://127.0.0.1:{port2}"
    app = root + "/app"                                     # the website is at /, the app at /app
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port2), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    port3 = free_port()
    mail_db = os.path.join(tmp, "mail.db")
    with_mail = subprocess.Popen([PY, "apps/accountant/server.py", "--port", str(port3), "--db", mail_db, "--email", "outbox", "--requests-per-minute", "100000"],
                                 cwd=ROOT, stdout=subprocess.DEVNULL, stderr=open(os.path.join(tmp, "mail-server.log"), "w"))
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port3), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    jobs = {  # name: (command, exit code that counts as right)
        "scans_pdf_photo_and_model_stand_in": ([PY, "scripts/test_scans.py"], 0),
        "operator_tool": ([PY, "scripts/test_admin.py"], 0),
        "modal_file_against_a_stand_in": ([PY, "scripts/test_modal_file.py"], 0),
        "work_tasks_chasing_and_assignment": ([PY, "scripts/test_work.py"], 0),
        "story_one_practice_its_team_and_a_client": ([PY, "scripts/demo_practice.py", "--out", os.path.join(tmp, "story"), "--no-film", "--port", str(free_port())], 0),
        "website_membership_support_operator": ([PY, "scripts/test_workflow_ui.py", "--url", app, "--business", "--db", os.path.join(tmp, "app.db")], 0),
        "practice_wide_and_client_phone": ([PY, "scripts/test_workflow_ui.py", "--url", app, "--client"], 0),
        "product_security_screens": ([PY, "scripts/test_workflow_ui.py", "--url", f"http://127.0.0.1:{port3}/app", "--security", "--db", mail_db], 0),
        "books_documents_to_pack": ([PY, "scripts/test_books.py"], 0),
        "found_invoices": ([PY, "scripts/run_found_invoices.py"], 0),
        "shell_cases": ([PY, "scripts/run_shell_cases.py"], 0),
        "shell_inside": ([PY, "scripts/test_shell.py"], 0),
        "gate_product_shell_T0_waits_for_owner": ([PY, "scripts/check_stage.py", "--goal-dir", "goals/product-shell", "--stage", "T0"], 1),
        "product_api_12_practices_at_once": ([PY, "scripts/test_product_api.py", "--url", root, "--practices", "12"], 0),
        "product_workflow_in_browser": ([PY, "scripts/test_workflow_ui.py", "--url", app, "--full"], 0),
        # The practice's screens are desktop first: the long walk-throughs above and below run them at desktop size. These two short runs
        # apply the UI rules to every practice screen at both sizes: phone width in dark colours, desktop in light.
        "product_ui_phone_dark": ([PY, "scripts/test_workflow_ui.py", "--url", app, "--scheme", "dark", "--screen", "phone"], 0),
        "product_ui_desktop_light": ([PY, "scripts/test_workflow_ui.py", "--url", app, "--scheme", "light", "--screen", "desktop"], 0),
        "product_demo_page": ([PY, "scripts/test_workflow_ui.py", "--demo", "apps/accountant/dist/index.html"], 0),
        "product_ui_static": ([PY, "scripts/check_ui.py", "--static", "apps/accountant/dist/index.html"], 0),
        "code_cases": ([PY, "scripts/run_code_cases.py"], 0),
        "tools_baseline": ([PY, "scripts/run_tools_baseline.py", "--goal-dir", GOAL], 0),
        "found_data": ([PY, "scripts/run_found_data.py", "--goal-dir", GOAL], 0),
        "gate_accountant_T0": ([PY, "scripts/check_stage.py", "--goal-dir", GOAL, "--stage", "T0"], 0),
        "gate_code_factory_T0_waits_for_owner": ([PY, "scripts/check_stage.py", "--goal-dir", "goals/code-factory", "--stage", "T0"], 1),
        "config": ([PY, "scripts/factory.py", "validate", "products/ai-accountant/product.json"], 0),
        "ui_static": ([PY, "scripts/check_ui.py", "--static", "apps/pack-review/dist/index.html"], 0),
        "api_under_load": ([PY, "scripts/test_api.py", "--url", url], 0),
        "ui_light_and_flows": ([PY, "scripts/check_ui.py", "--url", url, "--scheme", "light", "--flows"], 0),
        "ui_dark": ([PY, "scripts/check_ui.py", "--url", url, "--scheme", "dark"], 0),
    }

    def run(item):
        name, (cmd, want) = item
        start = time.time()
        out = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        lines = [l for l in (out.stdout + out.stderr).splitlines() if l.strip() and not l.startswith(("[agent-proxy]", "- ", "If you", "Allowed", "Use the"))]
        fails = [l for l in lines if "status=fail" in l or "passed=false" in l or "Traceback" in l or "Error" in l]
        return name, out.returncode == want, time.time() - start, lines[-1] if lines else "", fails

    start = time.time()
    try:
        with ThreadPoolExecutor(len(jobs)) as pool:
            results = list(pool.map(run, jobs.items()))
    finally:
        server.terminate()
        product.terminate()
        with_mail.terminate()
    log = open(os.path.join(tmp, "server.log")).read() + open(os.path.join(tmp, "mail-server.log")).read()
    print(f"product_server errors_logged={log.count('Traceback')}")
    bad = 0
    for name, ok, secs, last, fails in results:
        bad += not ok
        print(f"job={name} status={'pass' if ok else 'fail'} secs={secs:.1f} last=\"{last[:110]}\"")
        if not ok:
            for line in fails[:5]:
                print(f"  {line[:160]}")
    print(f"test_all jobs={len(results)} parallel={len(jobs)} cores={os.cpu_count()} failed={bad} wall_secs={time.time() - start:.1f}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
