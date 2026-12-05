"""Isolated code execution for CODEPHANTOM AI.

Back-ends, chosen automatically (or select RUN_BACKEND=jdoodle):
  1. JDoodle  -> set JDOODLE_CLIENT_ID and JDOODLE_CLIENT_SECRET
  2. Judge0   -> set JUDGE0_URL (and JUDGE0_TOKEN if your instance needs one)
  3. Docker   -> every run is a throw-away container with NO network, capped CPU / memory /
                 processes / time, read-only root filesystem, all capabilities dropped and an
                 unprivileged user. Code never runs inside the Flask process.
If neither is available, running is disabled and the UI says so.
"""
import base64
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from urllib.parse import urlsplit

import requests

RUN_TIMEOUT = int(os.getenv("RUN_TIMEOUT", "5"))        # seconds of program run time
RUN_MEMORY = os.getenv("RUN_MEMORY", "512m")
MAX_OUT = 20_000                                        # chars of stdout / stderr returned
MAX_CODE = 50_000
MAX_STDIN = 10_000
_tl = threading.local()
_slots = threading.BoundedSemaphore(int(os.getenv("RUN_CONCURRENCY", "2")))

# key = lower-case UI language name
DOCKER_LANGS = {
    "python":     dict(img="python:3.12-alpine",       file="main.py",   run="python3 main.py"),
    "javascript": dict(img="node:20-alpine",           file="main.js",   run="node main.js"),
    "c":          dict(img="gcc:13",                   file="main.c",    build="gcc -O2 -o main main.c -lm", run="./main"),
    "c++":        dict(img="gcc:13",                   file="main.cpp",  build="g++ -O2 -std=c++17 -o main main.cpp", run="./main"),
    "java":       dict(img="eclipse-temurin:21-jdk-alpine", file="Main.java", build="javac Main.java", run="java -Xmx192m -Xss512k Main"),
    "go":         dict(img="golang:1.22-alpine",       file="main.go",   build="go build -o main main.go", run="./main"),
    "rust":       dict(img="rust:1.80-alpine",         file="main.rs",   build="rustc -O -o main main.rs", run="./main"),
    "php":        dict(img="php:8.3-cli-alpine",       file="main.php",  run="php main.php"),
    "ruby":       dict(img="ruby:3.3-alpine",          file="main.rb",   run="ruby main.rb"),
    "bash":       dict(img="bash:5.2",                 file="main.sh",   run="bash main.sh"),
}
# Judge0 CE / Extra CE language IDs used by the 16-language selector.
# Extra CE is required for the full set on hosted providers.
JUDGE0_IDS = {
    "python": 71, "javascript": 63, "typescript": 74, "java": 62,
    "c": 50, "c++": 54, "c#": 51, "go": 60, "rust": 73,
    "php": 68, "ruby": 72, "swift": 83, "kotlin": 78,
    "sql": 82, "r": 80, "bash": 46,
}


# JDoodle REST single-file runtimes. Version index is the provider's list position,
# not the language's release number. Overrides are optional; see JDoodle's docs.
JDOODLE_LANGS = {
    "python": ("python3", "6"), "javascript": ("nodejs", "7"),
    "typescript": ("typescript", "1"), "java": ("java", "6"),
    "c": ("c", "7"), "c++": ("cpp17", "3"), "c#": ("csharp", "6"),
    "go": ("go", "6"), "rust": ("rust", "6"), "php": ("php", "6"),
    "ruby": ("ruby", "6"), "swift": ("swift", "6"), "kotlin": ("kotlin", "5"),
    "sql": ("sql", "6"), "r": ("r", "6"), "bash": ("bash", "6"),
}
JDOODLE_EXECUTE_URL = "https://api.jdoodle.com/v1/execute"


# ── Local runner: for developing on YOUR OWN machine only. NOT isolated (no memory cap, no network block). ──
EXE = ".exe" if os.name == "nt" else ""
LOCAL_LANGS = {   # tool that must exist on PATH (None = always available)
    "python":     dict(tool=None,    file="main.py",   run=[sys.executable, "main.py"]),
    "javascript": dict(tool="node",  file="main.js",   run=["node", "main.js"]),
    "c":          dict(tool="gcc",   file="main.c",    build=["gcc", "-O2", "-o", "main" + EXE, "main.c", "-lm"], run=["{exe}"]),
    "c++":        dict(tool="g++",   file="main.cpp",  build=["g++", "-O2", "-std=c++17", "-o", "main" + EXE, "main.cpp"], run=["{exe}"]),
    "java":       dict(tool="javac", file="Main.java", build=["javac", "Main.java"], run=["java", "-Xmx256m", "Main"], also="java"),
    "go":         dict(tool="go",    file="main.go",   build=["go", "build", "-o", "main" + EXE, "main.go"], run=["{exe}"]),
    "rust":       dict(tool="rustc", file="main.rs",   build=["rustc", "-O", "-o", "main" + EXE, "main.rs"], run=["{exe}"]),
    "php":        dict(tool="php",   file="main.php",  run=["php", "main.php"]),
    "ruby":       dict(tool="ruby",  file="main.rb",   run=["ruby", "main.rb"]),
    "bash":       dict(tool="bash",  file="main.sh",   run=["bash", "main.sh"]),
}


def _local_allowed() -> bool:
    # Never expose the development subprocess runner on Render or production.
    # It has no container isolation; use a separate isolated service instead.
    if os.getenv("APP_ENV", "development").lower() == "production" or os.getenv("RENDER") == "true":
        return False
    flag = os.getenv("LOCAL_RUN", "auto").lower()
    if flag in ("0", "false", "off"):
        return False
    if flag in ("1", "true", "on"):
        return True
    return (os.getenv("APP_ENV", "development").lower() != "production"
            and os.getenv("HOST", "127.0.0.1") in ("127.0.0.1", "localhost"))


def _local_langs():
    return sorted(k for k, v in LOCAL_LANGS.items()
                  if (v["tool"] is None or shutil.which(v["tool"])) and (not v.get("also") or shutil.which(v["also"])))


def _safe_env(work):
    """Child gets no secrets: GROQ_API_KEY and the rest of your environment are NOT passed on."""
    keep = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "COMSPEC", "PATHEXT", "WINDIR", "LANG") if k in os.environ}
    keep.update(TEMP=work, TMP=work, TMPDIR=work, HOME=work, USERPROFILE=work, GOCACHE=os.path.join(work, ".gocache"),
                PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    return keep


def _run_local(lang, code, stdin, files=None, entry=None):
    spec = LOCAL_LANGS[lang]
    work = tempfile.mkdtemp(prefix="cp_")
    env = _safe_env(work)
    exe = os.path.join(work, "main" + EXE)
    fix = lambda cmd: [exe if c == "{exe}" else c for c in cmd]
    try:
        main = entry or spec["file"]
        for rel, text in (files or {main: code}).items():
            dest = os.path.join(work, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "w", encoding="utf-8") as f:
                f.write(text)
        start = time.time()
        if spec.get("build"):
            try:
                b = subprocess.run(spec["build"], cwd=work, env=env, capture_output=True, timeout=40)
            except subprocess.TimeoutExpired:
                return dict(status="compile_error", stdout="", stderr="Compilation took too long.", exit_code=None, time_ms=None)
            if b.returncode != 0:
                msg = (b.stderr + b.stdout).decode("utf-8", "replace")
                return dict(status="compile_error", stdout="", stderr=_clip(msg), exit_code=b.returncode, time_ms=None)
        t0 = time.time()
        try:
            p = subprocess.run(fix([main if c == spec["file"] else c for c in spec["run"]]), cwd=work, env=env, input=stdin.encode(), capture_output=True, timeout=RUN_TIMEOUT)
        except subprocess.TimeoutExpired as e:
            return dict(status="timeout", stdout=_clip((e.stdout or b"").decode("utf-8", "replace")),
                        stderr=f"Time limit exceeded ({RUN_TIMEOUT} s).", exit_code=None, time_ms=int((time.time() - t0) * 1000))
        except OSError as e:
            raise SandboxError(f"Could not start the program: {e}")
        ms = int((time.time() - t0) * 1000)
        return dict(status="ok" if p.returncode == 0 else "runtime_error", stdout=_clip(p.stdout.decode("utf-8", "replace")),
                    stderr=_clip(p.stderr.decode("utf-8", "replace")), exit_code=p.returncode, time_ms=ms)
    finally:
        shutil.rmtree(work, ignore_errors=True)


class SandboxError(Exception):
    """Execution infrastructure problem (not a problem in the user's code)."""


_docker_cache = (0.0, False)


def _docker_ok() -> bool:
    global _docker_cache
    ts, ok = _docker_cache
    if time.time() - ts < 30:
        return ok
    ok = False
    if shutil.which("docker"):
        try:
            ok = subprocess.run(["docker", "info"], capture_output=True, timeout=6).returncode == 0
        except (subprocess.SubprocessError, OSError):
            ok = False
    _docker_cache = (time.time(), ok)
    return ok


def _judge0_ready() -> bool:
    """A RapidAPI endpoint needs its RapidAPI key; self-hosted Judge0 may use X-Auth-Token or no auth."""
    url = os.getenv("JUDGE0_URL", "").strip()
    if not url:
        return False
    host = (urlsplit(url).hostname or "").lower()
    if host.endswith("rapidapi.com"):
        return bool(os.getenv("JUDGE0_RAPIDAPI_KEY", "").strip())
    return True


def _jdoodle_ready() -> bool:
    return bool(os.getenv("JDOODLE_CLIENT_ID", "").strip() and
                os.getenv("JDOODLE_CLIENT_SECRET", "").strip())


def backend():
    selected = os.getenv("RUN_BACKEND", "auto").strip().lower()
    # An explicit choice never silently falls back to another (possibly paid) provider.
    if selected == "jdoodle":
        return "jdoodle" if _jdoodle_ready() else None
    if selected == "judge0":
        return "judge0" if _judge0_ready() else None
    if selected not in ("auto", ""):
        return None
    if _jdoodle_ready():
        return "jdoodle"
    if _judge0_ready():
        return "judge0"
    if _docker_ok():
        return "docker"
    return "local" if _local_allowed() and _local_langs() else None


def languages():
    b = backend()
    if b == "jdoodle":
        return sorted(JDOODLE_LANGS)
    if b == "judge0":
        return sorted(JUDGE0_IDS)
    if b == "docker":
        return sorted(DOCKER_LANGS)
    return _local_langs() if b == "local" else []


def _clip(text: str) -> str:
    limit = getattr(_tl, "limit", MAX_OUT)
    return text if len(text) <= limit else text[:limit] + "\n…[output truncated]"


# ───────────────────────── Docker ─────────────────────────
def _run_docker(spec, code, stdin, files=None, entry=None):
    work = tempfile.mkdtemp(prefix="cp_")
    name = "cp_" + uuid.uuid4().hex[:12]
    try:
        os.chmod(work, 0o777)
        main = entry or spec["file"]
        for rel, text in (files or {main: code}).items():
            dest = os.path.join(work, rel)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "w", encoding="utf-8") as f:
                f.write(text)
        for root_dir, dirs, _ in os.walk(work):
            for dname in dirs:
                os.chmod(os.path.join(root_dir, dname), 0o777)
        run_cmd = spec["run"].replace(spec["file"], shlex.quote(main))
        steps = []
        if spec.get("build"):
            steps.append(f"timeout 30 {spec['build']} 2>.build.log || {{ touch .build_failed; cat .build.log >&2; exit 1; }}")
        steps.append(f"timeout {RUN_TIMEOUT} {run_cmd}; rc=$?; case $rc in 124|137|143) touch .timed_out;; esac; exit $rc")
        cmd = [
            "docker", "run", "--rm", "-i", "--name", name, "--pull", "never",
            "--network", "none", "--memory", RUN_MEMORY, "--memory-swap", RUN_MEMORY, "--cpus", "1",
            "--pids-limit", "128", "--read-only", "--tmpfs", "/tmp:rw,exec,size=128m",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--user", "65534:65534",
            "--ulimit", "fsize=10485760", "--ulimit", "nofile=256",
            "-e", "HOME=/tmp", "-e", "GOCACHE=/tmp/gocache", "-e", "CARGO_HOME=/tmp/cargo",
            "-v", f"{work}:/work:rw", "-w", "/work", spec["img"], "sh", "-c", "\n".join(steps),
        ]
        start = time.time()
        try:
            p = subprocess.run(cmd, input=stdin.encode(), capture_output=True, timeout=RUN_TIMEOUT + 45)
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "kill", name], capture_output=True)
            return dict(status="timeout", stdout="", stderr=f"Time limit exceeded ({RUN_TIMEOUT} s).", exit_code=None,
                        time_ms=int((time.time() - start) * 1000))
        ms = int((time.time() - start) * 1000)
        out = p.stdout.decode("utf-8", "replace")
        err = p.stderr.decode("utf-8", "replace")
        if "Unable to find image" in err or "No such image" in err:
            raise SandboxError(f"Sandbox image {spec['img']} is missing. Run ./pull_images.sh once, then retry.")
        if p.returncode == 125:
            raise SandboxError("Docker could not start the sandbox: " + err.strip()[:300])
        if os.path.exists(os.path.join(work, ".build_failed")):
            status = "compile_error"
        elif os.path.exists(os.path.join(work, ".timed_out")):
            status, err = "timeout", (err + f"\nTime limit exceeded ({RUN_TIMEOUT} s).").strip()
        elif p.returncode == 0:
            status = "ok"
        elif p.returncode == 137:
            status, err = "killed", (err + "\nProcess was killed (likely out of memory).").strip()
        else:
            status = "runtime_error"
        return dict(status=status, stdout=_clip(out), stderr=_clip(err), exit_code=p.returncode, time_ms=ms)
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ───────────────────────── Judge0 ─────────────────────────
def _b64(s): return base64.b64encode(s.encode()).decode()
def _unb64(s): return base64.b64decode(s).decode("utf-8", "replace") if s else ""


def _judge0_headers():
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    rapid_key = os.getenv("JUDGE0_RAPIDAPI_KEY", "").strip()
    if rapid_key:
        url_host = (urlsplit(os.environ["JUDGE0_URL"]).hostname or "").lower()
        rapid_host = os.getenv("JUDGE0_RAPIDAPI_HOST", "").strip() or url_host
        headers["X-RapidAPI-Key"] = rapid_key
        headers["X-RapidAPI-Host"] = rapid_host
    token = os.getenv("JUDGE0_TOKEN", "").strip()
    if token:
        headers["X-Auth-Token"] = token
    return headers


def _judge0_error(response, action):
    try:
        body = response.json()
        detail = body.get("error") or body.get("message") or body
    except ValueError:
        detail = (response.text or "").strip()[:300]
    if response.status_code in (401, 403):
        return SandboxError("Judge0 authentication failed. Check JUDGE0_RAPIDAPI_KEY / JUDGE0_TOKEN and the configured host.")
    if response.status_code == 429:
        return SandboxError("Judge0 rate limit reached. Check your API plan or wait before running again.")
    if response.status_code == 422:
        return SandboxError(f"Judge0 rejected this language or request. Confirm the configured Judge0 Extra CE provider supports it. Details: {str(detail)[:300]}")
    return SandboxError(f"Judge0 {action} failed (HTTP {response.status_code}): {str(detail)[:300]}")


def _run_judge0(lang, code, stdin):
    """Submit to Judge0 and poll its token; wait=true is disabled on some official hosts."""
    base = os.environ["JUDGE0_URL"].rstrip("/")
    headers = _judge0_headers()
    body = {
        "source_code": _b64(code),
        "language_id": JUDGE0_IDS[lang],
        "stdin": _b64(stdin),
        "cpu_time_limit": RUN_TIMEOUT,
        "wall_time_limit": min(max(RUN_TIMEOUT * 2, 10), 20),
        "memory_limit": 256000,
        "enable_network": False,
    }
    try:
        created = requests.post(
            base + "/submissions",
            params={"base64_encoded": "true", "wait": "false"},
            json=body, headers=headers, timeout=(6, 20),
        )
        if not created.ok:
            raise _judge0_error(created, "submission")
        submission = created.json()
        token = submission.get("token")
        if not token:
            # Some compatible services may return the finished result directly.
            if submission.get("status") or submission.get("status_id"):
                result = submission
            else:
                raise SandboxError("Judge0 did not return a submission token. Check the provider response and API plan.")
        else:
            result = None
            fields = "stdout,stderr,compile_output,message,status,exit_code,time,memory"
            poll_url = base + "/submissions/" + str(token)
            deadline = time.monotonic() + float(os.getenv("JUDGE0_POLL_TIMEOUT", "40"))
            while time.monotonic() < deadline:
                time.sleep(float(os.getenv("JUDGE0_POLL_INTERVAL", "0.45")))
                polled = requests.get(
                    poll_url,
                    params={"base64_encoded": "true", "fields": fields},
                    headers=headers, timeout=(6, 15),
                )
                if not polled.ok:
                    raise _judge0_error(polled, "result lookup")
                result = polled.json()
                status_obj = result.get("status") or {}
                status_id = status_obj.get("id", result.get("status_id", 0))
                try:
                    status_id = int(status_id)
                except (TypeError, ValueError):
                    status_id = 0
                if status_id not in (1, 2):
                    break
            else:
                return dict(status="timeout", stdout="", stderr="Judge0 queue timed out before the program finished.",
                            exit_code=None, time_ms=None, memory_kb=None)

        status_obj = result.get("status") or {}
        status_id = status_obj.get("id", result.get("status_id", 0))
        try:
            status_id = int(status_id)
        except (TypeError, ValueError):
            status_id = 0
        status_map = {
            3: "ok", 4: "wrong_answer", 5: "timeout", 6: "compile_error",
            13: "internal_error", 14: "runtime_error",
        }
        status = status_map.get(status_id, "runtime_error" if status_id in range(7, 13) else "runtime_error")
        stdout = _unb64(result.get("stdout"))
        stderr = _unb64(result.get("stderr"))
        compile_output = _unb64(result.get("compile_output"))
        message = _unb64(result.get("message"))
        if status == "compile_error":
            stderr = compile_output or stderr or message
        elif status == "internal_error":
            stderr = message or stderr or "Judge0 reported an internal execution error."
        elif status == "timeout":
            stderr = stderr or f"Time limit exceeded ({RUN_TIMEOUT} s)."
        elif status == "wrong_answer":
            stderr = stderr or "The execution service reported a wrong-answer status."
        t = result.get("time")
        return dict(
            status=status,
            stdout=_clip(stdout),
            stderr=_clip(stderr),
            exit_code=result.get("exit_code"),
            time_ms=int(float(t) * 1000) if t not in (None, "") else None,
            memory_kb=result.get("memory"),
        )
    except SandboxError:
        raise
    except requests.RequestException as e:
        raise SandboxError(f"Could not reach Judge0. Check JUDGE0_URL and provider availability: {e}")
    except (ValueError, TypeError) as e:
        raise SandboxError(f"Judge0 returned an invalid response: {e}")


# ───────────────────────── JDoodle ─────────────────────────
def _jdoodle_int(value):
    try:
        if isinstance(value, bool):
            return None
        return int(value) if value not in (None, "") else None
    except (ValueError, TypeError, OverflowError):
        return None


def _jdoodle_error(code):
    if code in (401, 403):
        return SandboxError("JDoodle credentials were not accepted. Check JDOODLE_CLIENT_ID and JDOODLE_CLIENT_SECRET.")
    if code == 429:
        return SandboxError("JDoodle daily credits are exhausted or the service is rate limited. Free credits reset at 00:00 UTC. No paid fallback was attempted.")
    return SandboxError(f"JDoodle rejected the execution request (status {code}). Check the provider's language/version support and service availability.")


def _run_jdoodle(lang, code, stdin):
    language, default_version = JDOODLE_LANGS[lang]
    version = os.getenv("JDOODLE_VERSION_" + language.upper(), default_version).strip()
    if not version.isdigit():
        raise SandboxError("Invalid JDoodle version index; use a numeric index from the provider's language list.")
    payload = {"clientId": os.environ["JDOODLE_CLIENT_ID"].strip(),
               "clientSecret": os.environ["JDOODLE_CLIENT_SECRET"].strip(),
               "script": code, "stdin": stdin, "language": language,
               "versionIndex": version}
    # Send only submitted code/input and the provider's own credentials. No app secrets,
    # extra credit features, network flag, retries, or redirects.
    try:
        response = requests.post(JDOODLE_EXECUTE_URL, json=payload,
                                 timeout=(5, 55), allow_redirects=False)
    except requests.Timeout:
        raise SandboxError("JDoodle did not respond in time. Check your remaining credits before retrying.") from None
    except requests.RequestException:
        raise SandboxError("Could not reach JDoodle. Check the execution service and try again.") from None
    if not response.ok or not 200 <= response.status_code < 300:
        raise _jdoodle_error(response.status_code)
    try:
        result = response.json()
    except (ValueError, TypeError):
        raise SandboxError("JDoodle returned an invalid response.") from None
    if not isinstance(result, dict):
        raise SandboxError("JDoodle returned an invalid response.")
    status_code = _jdoodle_int(result.get("statusCode"))
    if status_code is not None and status_code != 200:
        raise _jdoodle_error(status_code)
    if result.get("error"):
        # Do not echo provider diagnostics containing request credentials to the browser.
        raise SandboxError("JDoodle returned an execution-service error. Check your credentials, credits and runtime selection.")
    if not isinstance(result.get("output"), str):
        raise SandboxError("JDoodle did not return program output.")
    output = result["output"]
    exit_code = _jdoodle_int(result.get("exitCode", result.get("exit_code")))
    # JDoodle's REST API may return combined output with HTTP 200 even for a failed
    # program. Never invent a successful process exit. Use explicit metadata if present.
    compiled = _jdoodle_int(result.get("compilationStatus"))
    success = result.get("isExecutionSuccess")
    if compiled == 1 or result.get("isCompiled") is False:
        status = "compile_error"
    elif success is False or (exit_code is not None and exit_code != 0):
        status = "runtime_error"
    elif success is True or exit_code == 0:
        status = "ok"
    else:
        status = "output_only"
    try:
        time_ms = max(0, int(float(result["cpuTime"]) * 1000))
    except (KeyError, ValueError, TypeError, OverflowError):
        time_ms = None
    return dict(status=status, stdout=_clip(output) if status in ("ok", "output_only") else "",
                stderr=_clip(output) if status in ("compile_error", "runtime_error") else "",
                exit_code=exit_code, time_ms=time_ms, memory_kb=_jdoodle_int(result.get("memory")),
                provider="jdoodle", combined_output=True)


def output_matches(result, expected):
    """Check actual reported text, not a guessed process exit code.

    Output-only providers can verify a nonempty expected output, but cannot prove
    a silent test or an assertion-only test succeeded without exit metadata.
    """
    def normalize(text):
        return "\n".join(line.rstrip() for line in str(text).replace("\r\n", "\n").split("\n")).strip()
    expected = normalize(expected)
    return (result["status"] == "ok" or (result["status"] == "output_only" and bool(expected))) and normalize(result["stdout"]) == expected


# ───────────────────────── public API ─────────────────────────
def execute(language: str, code: str, stdin: str = "", max_out: int = None, max_code: int = None):
    lang = language.strip().lower()
    b = backend()
    if not b:
        raise SandboxError("Code execution is not configured. Add JDOODLE_CLIENT_ID and JDOODLE_CLIENT_SECRET in your local .env or Render Environment (or configure Judge0 / local Docker).")
    if lang not in languages():
        raise SandboxError(f"Running {language} is not enabled on this server.")
    if len(code) > (max_code or MAX_CODE):
        raise SandboxError("Code is too long to run.")
    if not _slots.acquire(timeout=10):
        raise SandboxError("The sandbox is busy. Try again in a few seconds.")
    _tl.limit = max_out or MAX_OUT
    try:
        if b == "jdoodle":
            return _run_jdoodle(lang, code, stdin[:MAX_STDIN])
        if b == "judge0":
            return _run_judge0(lang, code, stdin[:MAX_STDIN])
        if b == "docker":
            return _run_docker(DOCKER_LANGS[lang], code, stdin[:MAX_STDIN])
        return _run_local(lang, code, stdin[:MAX_STDIN])
    finally:
        _slots.release()


# ───────────────────────── multi-file projects ─────────────────────────
MULTI_FILE = {"python", "javascript", "ruby", "php", "bash"}      # interpreted languages: all files are written, entry is run
MAX_PROJECT = 700_000


def safe_rel(p: str) -> str:
    """Normalise a project path; reject anything that could escape the work directory."""
    p = str(p).replace("\\", "/").strip().lstrip("/")
    parts = [x for x in p.split("/") if x not in ("", ".")]
    if not parts or any(x == ".." for x in parts) or len("/".join(parts)) > 200 or ":" in parts[0]:
        raise SandboxError(f"Unsafe file path: {p!r}")
    return "/".join(parts)


def execute_files(language: str, files: dict, entry: str, stdin: str = "", max_out: int = None):
    """Run `entry` from a project. Interpreted languages see every file; compiled languages run the entry file alone."""
    lang = language.strip().lower()
    entry = safe_rel(entry)
    files = {safe_rel(k): v for k, v in files.items()}
    if entry not in files:
        raise SandboxError(f"Entry file {entry} is not in the project.")
    if sum(len(v) for v in files.values()) > MAX_PROJECT:
        raise SandboxError("The project is too large to run.")
    if lang not in MULTI_FILE or len(files) == 1:
        return execute(language, files[entry], stdin, max_out=max_out)
    b = backend()
    if not b or lang not in languages():
        raise SandboxError(f"Running {language} is not enabled on this server.")
    if b in ("judge0", "jdoodle"):
        raise SandboxError("This hosted runner supports single-file execution in CODEPHANTOM AI. Multi-file project execution needs local Docker or a separately implemented isolated project runner.")
    if not _slots.acquire(timeout=10):
        raise SandboxError("The sandbox is busy. Try again in a few seconds.")
    _tl.limit = max_out or MAX_OUT
    try:
        if b == "docker":
            return _run_docker(DOCKER_LANGS[lang], files[entry], stdin[:MAX_STDIN], files=files, entry=entry)
        return _run_local(lang, files[entry], stdin[:MAX_STDIN], files=files, entry=entry)
    finally:
        _slots.release()
