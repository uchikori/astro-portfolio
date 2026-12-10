"""Read-only candidate smoke while the restored Local site is actually stopped."""
import pathlib
import socket
import subprocess
import sys
import shutil
import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORTS = (10107, 10108)  # shin-pf's observed Local nginx/MySQL ports, not other sites

def require_cms_offline():
    # Local's router may remain running even when this specific site is stopped.
    for port in PORTS:
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=1):
                raise RuntimeError("Local site service port is still listening: " + str(port))
        except (ConnectionRefusedError, TimeoutError):
            pass
    session = requests.Session()
    session.trust_env = False
    try:
        response = session.post("http://shin-pf.local/graphql",
            json={"query":"{allWebTips(first:1){nodes{databaseId}}}"},
            timeout=5, allow_redirects=False)
        # The Local router can serve a static nginx 405 page for POST
        # after a site is stopped. Confirm its GET error page as well.
        router_get = session.get("http://shin-pf.local/graphql",
            timeout=5, allow_redirects=False)
        stopped_get = router_get.status_code in (502, 503, 504)
        stopped_post = response.status_code in (502, 503, 504) or (
            response.status_code == 405
            and "nginx" in response.headers.get("Server", "").lower()
            and "405 Not Allowed" in response.text
            and "local-error-page-assets" in router_get.text
        )
        if not (stopped_get and stopped_post):
            raise RuntimeError("Local router still responds for the site; verify it is stopped")
    except requests.exceptions.ConnectionError:
        pass
    except requests.exceptions.Timeout:
        # Timeout alone is not proof of a stopped site, but both site service ports
        # were independently checked above.
        pass
    finally:
        session.close()

def main():
    volta = shutil.which("volta")
    if not volta:
        raise RuntimeError("Volta missing")
    require_cms_offline()
    print("Local site services stopped: PASS", flush=True)
    for label, cmd in [
        ("candidate smoke",[sys.executable,"-B","scripts/candidate-smoke.py"]),
        ("candidate browser QA",[volta,"run","--node","22.22.2","node","scripts/candidate-feature-qa.mjs"]),
        ("D1 receipt summary",[sys.executable,"-B","scripts/contact-ops.py","summary","--check"]),
    ]:
        print("Running "+label,flush=True)
        subprocess.run(cmd,cwd=ROOT,check=True)
    require_cms_offline()
    print("Cloudflare candidate independently served while Local site was stopped: PASS",flush=True)
    print("No contact submission, customer mail, deploy, or DNS mutation performed.",flush=True)

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("Stopped: "+(str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__),file=sys.stderr)
        sys.exit(1)
