"""Isolated scanner configuration and bounded subprocess execution."""
import os
from pathlib import Path
import signal
import ssl
import subprocess
import sys


def run_process(command, *, cwd=None, env=None, stdout=None, stderr=None, timeout=300):
    """On timeout, stop this invocation's process tree and report the timeout."""
    options = {"start_new_session": True} if os.name == "posix" else {
        "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    process = subprocess.Popen(command, cwd=cwd, env=env, stdout=stdout,
                               stderr=stderr, **options)
    try:
        code = process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        if os.name == "posix":
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        else:
            # taskkill /T terminates workers as well as the parent on Windows.
            try:
                subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=5, check=True)
            except (OSError, subprocess.SubprocessError):
                process.kill()
                process.wait(timeout=5)
                raise RuntimeError("Scanner timed out; worker-tree termination could not be confirmed") from None
        process.wait(timeout=5)
        raise
    return subprocess.CompletedProcess(command, code)


def scanner_version(scanner, log, env, timeout=15):
    """Preserve diagnostics separately so stderr warnings do not change version identity."""
    log = Path(log)
    out, err = log.with_suffix('.stdout.log'), log.with_suffix('.stderr.log')
    try:
        with out.open('w', encoding='utf-8') as stdout, err.open('w', encoding='utf-8') as stderr:
            result = run_process([str(scanner), '--version'], cwd=log.parent, env=env,
                                 stdout=stdout, stderr=stderr, timeout=timeout)
    finally:
        log.write_text(out.read_text(encoding='utf-8') + err.read_text(encoding='utf-8'), encoding='utf-8')
    return result, out.read_text(encoding='utf-8').strip()


def scanner_environment(directory, scanner, ca_bundle=None):
    """Keep settings/logs local and use a trusted CA file without disabling TLS."""
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.pop("SEMGREP_APP_TOKEN", None)
    env.update({"SEMGREP_LOG_FILE": str(directory / "semgrep.log"),
                "SEMGREP_SETTINGS_FILE": str(directory / "settings.yml"),
                "SEMGREP_VERSION_CACHE_PATH": str(directory / "version-cache"),
                "SEMGREP_SEND_METRICS": "off", "SEMGREP_ENABLE_VERSION_CHECK": "0",
                "SEMGREP_GIT_COMMAND_TIMEOUT": "15"})
    bundle = ca_bundle or env.get("SSL_CERT_FILE") or env.get("REQUESTS_CA_BUNDLE")
    if bundle:
        bundle = Path(bundle).expanduser().resolve(strict=True)
        if not bundle.is_file():
            raise ValueError("CA bundle must be a readable certificate file")
    else:
        # Semgrep's environment includes certifi. The Python wrapper may run
        # under another interpreter, so ask the scanner's adjacent interpreter.
        adjacent = Path(scanner).parent / ("python.exe" if os.name == "nt" else "python")
        interpreter = str(adjacent) if adjacent.is_file() else sys.executable
        try:
            result = subprocess.run([interpreter, "-B", "-c", "import certifi; print(certifi.where())"],
                                    env=env, capture_output=True, text=True, timeout=10, check=True)
            candidate = Path(result.stdout.strip())
            bundle = candidate.resolve() if candidate.is_file() else None
        except (OSError, ValueError, subprocess.SubprocessError):
            candidate = ssl.get_default_verify_paths().cafile
            bundle = Path(candidate).resolve() if candidate and Path(candidate).is_file() else None
    if bundle:
        env["SSL_CERT_FILE"] = str(bundle)
        if ca_bundle or not env.get("REQUESTS_CA_BUNDLE"):
            env["REQUESTS_CA_BUNDLE"] = str(bundle)
    return env, {"directory": str(directory), "ca_bundle": str(bundle) if bundle else None}
