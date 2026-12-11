"""Daily site update. Default: verify only. Explicit interactive --publish required."""
import argparse
import concurrent.futures
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit

import requests
from ops_paths import ops_dir, wrangler_path
from build_stamp import NAME as STAMP_NAME, validate as validate_stamp, read as read_stamp, meta_bytes
from release_progress import show

ROOT = Path(__file__).resolve().parents[1]
OPS = ops_dir(ROOT)
CONFIG = ROOT / "worker/wrangler.production.jsonc"
DIST = ROOT / "dist-production"
MANIFEST = ROOT / ".astro/cms-downloads-production.json"
HOST = "https://www.uchiwa-design.net"
NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
SECRET_NAMES = {"SMTP2GO_API_KEY", "TURNSTILE_SECRET"}


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def source():
    require(git("branch", "--show-current") == "master", "Use the master branch.")
    require(not git("status", "--porcelain"), "Commit or review source changes first.")
    return git("rev-parse", "HEAD")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def version_id(value):
    require(isinstance(value, str) and str(uuid.UUID(value)) == value, "Invalid Worker version ID")
    return value


def deployment_timestamp(value):
    # Python 3.10 fromisoformat accepts only 3 or 6 fractional digits.
    # Cloudflare can omit trailing zeroes (e.g. .49084Z).
    require(isinstance(value, str), "Invalid deployment timestamp.")
    normalized = re.sub(r"\.(\d{1,9})(?=Z$|[+-]\d{2}:\d{2}$)",
                        lambda m: "." + m.group(1).ljust(6, "0")[:6], value)
    try:
        parsed = dt.datetime.fromisoformat(normalized.replace("Z", "+00:00"))
    except ValueError:
        raise RuntimeError("Invalid Cloudflare deployment timestamp.") from None
    require(parsed.tzinfo is not None, "Deployment timestamp lacks a timezone.")
    return parsed


def active_version(deployments):
    require(isinstance(deployments, list) and deployments, "No production deployment found.")
    latest = max(deployments, key=lambda d: deployment_timestamp(d["created_on"]))
    versions = latest["versions"]
    require(len(versions) == 1 and versions[0]["percentage"] == 100, "Production uses split traffic; review manually.")
    return version_id(versions[0]["version_id"])


def check_bindings(version, config):
    bindings = version["resources"]["bindings"]
    by_name = {b["name"]: b for b in bindings}
    expected = set(config["vars"]) | SECRET_NAMES | {"ASSETS", "CONTACT_DB", "CONTACT_MONITOR_EMAIL"}
    require(len(by_name) == len(bindings) and set(by_name) == expected, "Production binding names differ.")
    for name, value in config["vars"].items():
        require(by_name[name].get("type") == "plain_text" and by_name[name].get("text") == value,
                "Production variable differs: " + name)
    require(by_name["ASSETS"]["type"] == "assets", "Static asset binding differs.")
    require(by_name["CONTACT_DB"]["type"] == "d1" and
            by_name["CONTACT_DB"]["database_id"] == config["d1_databases"][0]["database_id"],
            "Production database differs.")
    email = by_name["CONTACT_MONITOR_EMAIL"]
    require(email["type"] == "send_email" and all(email.get(k) == config["send_email"][0][k]
            for k in ("destination_address", "allowed_sender_addresses")), "Monitor binding differs.")
    require(all(by_name[k]["type"] == "secret_text" for k in SECRET_NAMES), "Production secrets missing.")
    runtime = version["resources"]["script_runtime"]
    require(runtime["compatibility_date"] == config["compatibility_date"], "Runtime compatibility differs.")
    require((runtime.get("compatibility_flags") or []) == (config.get("compatibility_flags") or []),
            "Runtime flags differ.")
    assets = runtime["assets"]
    require(assets.get("not_found_handling") == config["assets"]["not_found_handling"] and
            assets.get("raw_run_worker_first") == config["assets"]["run_worker_first"],
            "Production asset routing differs.")


def wrangler(*args, json_output=False):
    volta = shutil.which("volta")
    require(volta and wrangler_path(ROOT).is_file(), "Pinned Wrangler tooling not found.")
    env = dict(os.environ, WRANGLER_SEND_METRICS="false")
    # Use the already authenticated local Wrangler profile, not ambient token overrides.
    for key in tuple(env):
        if key.upper().startswith(("CLOUDFLARE_", "CF_API_", "WRANGLER_API_")):
            env.pop(key)
    result = subprocess.run([volta, "run", "--node", "22.22.2", "node",
        str(wrangler_path(ROOT)), *args, "--config", str(CONFIG)], cwd=ROOT,
        env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=1800)
    require(result.returncode == 0, "Wrangler operation failed: " + " ".join(args[:2]) +
            ". Check the Cloudflare dashboard before retrying.")
    if json_output:
        return json.loads(result.stdout)
    return result.stdout.decode("utf-8", errors="replace")


def current(config):
    active = active_version(wrangler("deployments", "list", "--json", json_output=True))
    detail = wrangler("versions", "view", active, "--json", json_output=True)
    require(detail["id"] == active, "Worker version response mismatch.")
    check_bindings(detail, config)
    return active


def paths_from_xml(content):
    paths = set()
    for loc in ET.fromstring(content).findall(".//s:url/s:loc", NS):
        url = urlsplit(loc.text)
        require(url.scheme == "https" and url.netloc == "www.uchiwa-design.net" and
                not url.query and not url.fragment, "Unexpected sitemap URL.")
        require(url.path not in paths, "Duplicate sitemap URL.")
        paths.add(url.path)
    require(paths, "Empty sitemap.")
    return paths


def get(path, fresh=False):
    # GET only. No form submit, analytics browser, cookies, or email.
    with requests.Session() as session:
        session.trust_env = False
        suffix = ("&" if "?" in path else "?") + "_build_check=" + uuid.uuid4().hex if fresh else ""
        return session.get(HOST + path + suffix, timeout=20, allow_redirects=False,
                           headers={"Cache-Control": "no-cache"})


def public_stamp():
    response = get("/" + STAMP_NAME, fresh=True)
    if response.status_code == 404:
        return None
    require(response.status_code == 200, "Public build information unavailable.")
    return validate_stamp(response.json())


def stamp_matches(local, public):
    return local is not None and public is not None and local == public


def format_date(info):
    date = dt.datetime.fromisoformat(info["built_at"].replace("Z", "+00:00"))
    return date.astimezone(dt.timezone(dt.timedelta(hours=9))).strftime("%Y/%m/%d %H:%M:%S JST")


def status():
    # Read-only; deliberately independent of Local and the Git working tree.
    deployments = wrangler("deployments", "list", "--json", json_output=True)
    print("Cloudflare の現在の配信バージョン:", active_version(deployments), flush=True)
    local = read_stamp(DIST) if (DIST / STAMP_NAME).is_file() else None
    public = public_stamp()
    for label, info in (("PC内の最終ビルド", local), ("本番サイトのビルド", public)):
        print(label + ":", format_date(info) + " / " + info["build_id"] if info else "識別情報なし", flush=True)
    if stamp_matches(local, public):
        home = get("/", fresh=True)
        require(home.status_code == 200 and meta_bytes(local) in home.content,
                "Public home page does not match its build information.")
        print("一致：PC内のビルドと本番の識別情報・トップページは同一です。", flush=True)
        print("未ビルドの WordPress 編集内容までは比較しません。", flush=True)
        return
    if not local or not public:
        print("判定不可：識別情報がないため、同一ビルドとは確認できません。", flush=True)
    else:
        print("不一致：PC内のビルドと本番は異なる版です。", flush=True)
    print("この確認は未ビルドの WordPress 編集内容までは比較しません。", flush=True)
    raise SystemExit(2)


def smoke(config, expected_paths=None, expected_build=None, display=False):
    response = get("/sitemap-0.xml", fresh=expected_build is not None)
    require(response.status_code == 200, "Public sitemap unavailable.")
    paths = paths_from_xml(response.content)
    if expected_paths is not None:
        require(paths == expected_paths, "Published sitemap differs from verified build.")
    if expected_build is not None:
        require(stamp_matches(expected_build, public_stamp()), "Public build ID does not match the verified build.")
    tag = meta_bytes(expected_build) if expected_build is not None else None
    api = get("/api/contact/config")
    require(api.status_code == 200 and api.json().get("sitekey") == config["vars"]["TURNSTILE_SITEKEY"],
            "Public contact config differs.")
    def check(path):
        r = get(path, fresh=expected_build is not None)
        require(r.status_code == 200 and r.headers.get("server", "").lower() == "cloudflare" and
                'name="uchiwa-environment" content="production"' in r.text,
                "Public page check failed: " + path)
        if tag is not None:
            require(tag in r.content, "Published page build ID differs: " + path)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        jobs = [pool.submit(check, path) for path in sorted(paths)]
        for done, job in enumerate(concurrent.futures.as_completed(jobs), 1):
            job.result()
            if display and (done == len(paths) or done % 10 == 0):
                show(94 + int(5 * done / len(paths)), f"公開ページのビルドID照合 {done}/{len(paths)}")
    return len(paths)


def report_paths():
    return set(OPS.glob("production-preflight-*/preflight.json"))


def verify_report(report, commit, config_hash, fresh, preflight):
    require(source() == commit and sha(CONFIG) == config_hash, "Source or config changed during update.")
    require(report["source_commit"] == commit and report["fresh_build"] is fresh and
            report["remote_deployment"] is False and report["contact"] == report["monitor"] == "enabled",
            "Preflight report does not match this run.")
    require(preflight.digest_tree(DIST) == report["artifacts"] and sha(MANIFEST) == report["manifest_sha256"],
            "Verified build artifacts changed.")
    require(read_stamp(DIST) == validate_stamp(report["build_info"]), "Verified build ID changed.")


def save(path, state):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    temp.replace(path)


def run(args):
    show(0, "サイト更新開始")
    commit = source()
    setup = load("prepare-production-config")
    preflight = load("preflight-production")
    setup.require_ignored()
    config = setup.live_config(setup.expected_config())
    require(setup.guard.load_json(CONFIG) == config, "Local live production config differs.")
    config_hash = sha(CONFIG)
    before = report_paths()
    fresh = not args.verify_existing
    result = subprocess.run([sys.executable, "-B", "scripts/preflight-production.py", "--live", "--update-progress",
                             *(["--fresh"] if fresh else [])], cwd=ROOT)
    require(result.returncode == 0, "Preflight failed; nothing published.")
    new = report_paths() - before
    require(len(new) == 1, "Cannot uniquely identify this preflight report.")
    report = json.loads(new.pop().read_text(encoding="utf-8"))
    verify_report(report, commit, config_hash, fresh, preflight)
    build_info = report["build_info"]
    show(77, "現在のCloudflare配信版・公開ページの確認")
    previous = current(config)
    count = smoke(config)
    state = {"source_commit": commit, "previous_version": previous, "preflight": report,
             "public_pages_before": count, "status": "verified_only"}
    journal = OPS / ("site-update-" + uuid.uuid4().hex + ".json")
    save(journal, state)
    print("事前検証・現在の本番サイトの検査に合格:", count, "ページ", flush=True)
    print("更新前のバージョン:", previous, flush=True)
    print("今回のビルド:", format_date(build_info), "/", build_info["build_id"], flush=True)
    if not args.publish:
        show(100, "検証完了（公開なし）")
        print("検証のみ完了。アップロード・公開は行っていません。", flush=True)
        return
    require(fresh and sys.stdin.isatty(), "Publishing requires a fresh build and interactive terminal.")
    show(80, "アップロードの確認待ち")
    if input("検証済みの版をアップロードしますか？（まだ公開しません） UPLOAD と入力: ").strip() != "UPLOAD":
        print("中止しました。アップロードしていません。")
        return
    verify_report(report, commit, config_hash, True, preflight)
    require(current(config) == previous, "Production changed during review.")
    state["status"] = "upload_started"
    save(journal, state)
    show(82, "Cloudflare へアップロード中（まだ非公開）")
    out = wrangler("versions", "upload", "--strict", "--tag", "site-" + uuid.uuid4().hex,
                   "--message", "Content update " + commit[:12])
    ids = re.findall(r"(?m)^\s*Worker Version ID:\s*([a-f0-9-]{36})\s*$", out)
    require(len(ids) == 1, "Cannot confirm uploaded version. Review dashboard; do not retry blindly.")
    uploaded = version_id(ids[0])
    require(uploaded != previous, "Upload returned the existing version.")
    state.update(status="uploaded_not_deployed", uploaded_version=uploaded)
    save(journal, state)
    detail = wrangler("versions", "view", uploaded, "--json", json_output=True)
    require(detail["id"] == uploaded, "Uploaded version response mismatch.")
    check_bindings(detail, config)
    require(current(config) == previous, "Production changed after upload.")
    show(88, "アップロード完了・公開の確認待ち")
    if input("本番サイトを新しい版 " + uploaded + " に切り替えますか？ PUBLISH と入力: ").strip() != "PUBLISH":
        print("中止しました。新しい版は公開されていません。")
        return
    verify_report(report, commit, config_hash, True, preflight)
    require(current(config) == previous, "Production changed during review.")
    state["status"] = "deployment_started"
    save(journal, state)
    show(90, "本番配信の切り替え")
    wrangler("versions", "deploy", uploaded + "@100", "--yes", "--message", "Content update " + commit[:12])
    state["status"] = "deployed_pending_verification"
    save(journal, state)
    try:
        show(94, "本番のバージョン・ビルドID確認")
        require(current(config) == uploaded, "Active production version differs.")
        expected = paths_from_xml((DIST / "sitemap-0.xml").read_bytes())
        # Allow a brief propagation delay, never retry a deployment automatically.
        for attempt in range(3):
            try:
                state["public_pages_after"] = smoke(config, expected, build_info, display=(attempt == 0))
                break
            except (RuntimeError, requests.RequestException):
                if attempt == 2:
                    raise
                time.sleep(5)
        require(current(config) == uploaded, "Production version changed during verification.")
        state["status"] = "verified_deployment"
        state["verified_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        save(journal, state)
        show(100, "公開完了・今回のビルドと本番が一致")
        print("公開・公開後検証完了:", state["public_pages_after"], "ページ")
        print("公開バージョン:", uploaded, flush=True)
        print("公開ビルド:", format_date(build_info), "/", build_info["build_id"], flush=True)
    except Exception:
        state["status"] = "deployment_needs_review"
        save(journal, state)
        print("管理画面で公開状態を確認してください。更新前のバージョン:", previous, file=sys.stderr)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true", help="Interactive upload and deployment confirmations.")
    parser.add_argument("--verify-existing", action="store_true", help="Verify existing build only; never publish.")
    parser.add_argument("--status", action="store_true", help="Compare local build identity with public site; no build or publish.")
    args = parser.parse_args()
    require(not (args.publish and args.verify_existing), "Existing artifacts cannot be published by this command.")
    require(not (args.status and (args.publish or args.verify_existing)), "Status cannot be combined with build or publish.")
    require(not args.publish or sys.stdin.isatty(), "Publishing requires an interactive terminal.")
    OPS.mkdir(parents=True, exist_ok=True)
    lock = OPS / "site-update.lock"
    try:
        with lock.open("x", encoding="utf-8") as f:
            f.write(str(os.getpid()))
    except FileExistsError:
        raise RuntimeError("Another update may be running. Review the private lock before retrying.") from None
    try:
        status() if args.status else run(args)
    finally:
        lock.unlink()


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as exc:
        print("更新を中止しました: " + (str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__),
              file=sys.stderr)
        sys.exit(1)
