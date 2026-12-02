"""Standalone Google Drive REST API v3 + OAuth 2.0 (PKCE) client (pure Python stdlib)."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

from .bundle_sync import apply_pull, mark_pushed, plan_pull, prepare_push
from .config_store import load_sync_config, save_sync_config
from .paths import SyncPaths
from .progress import update_progress

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
OAUTH_SCOPES = "https://www.googleapis.com/auth/drive.file https://www.googleapis.com/auth/userinfo.email"


def oauth_store_path(paths: SyncPaths) -> Path:
    return paths.plugin_data_dir / "gdrive-oauth.local.json"


def load_oauth_store(paths: SyncPaths) -> dict[str, Any]:
    p = oauth_store_path(paths)
    if not p.exists():
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_oauth_store(paths: SyncPaths, data: dict[str, Any]) -> Path:
    p = oauth_store_path(paths)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    if os.name != "nt":
        try:
            os.chmod(p, 0o600)
        except Exception:
            pass
    return p


def save_oauth_client(paths: SyncPaths, client_id: str, client_secret: str = "") -> dict[str, Any]:
    cid = client_id.strip()
    if not cid:
        return {"ok": False, "error": "OAuth Client ID is required"}
    store = load_oauth_store(paths)
    store["clientId"] = cid
    if client_secret.strip():
        store["clientSecret"] = client_secret.strip()
    save_oauth_store(paths, store)
    return {"ok": True, "oauth": oauth_status(paths)}


def clear_oauth_tokens(paths: SyncPaths) -> dict[str, Any]:
    store = load_oauth_store(paths)
    for k in ("accessToken", "refreshToken", "expiresAt", "email", "scope"):
        store.pop(k, None)
    save_oauth_store(paths, store)
    return {"ok": True, "oauth": oauth_status(paths)}


def oauth_status(paths: SyncPaths) -> dict[str, Any]:
    """Return non-secret OAuth status for UI display."""
    store = load_oauth_store(paths)
    cid = str(store.get("clientId") or "")
    has_refresh = bool(store.get("refreshToken"))
    has_access = bool(store.get("accessToken"))
    preview = (cid[:14] + "..." + cid[-18:]) if len(cid) > 36 else cid
    return {
        "configured": bool(cid),
        "authorized": bool(cid and (has_refresh or has_access)),
        "email": str(store.get("email") or ""),
        "hasRefreshToken": has_refresh,
        "clientIdPreview": preview,
    }


def generate_pkce_pair() -> tuple[str, str]:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode("ascii")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    return verifier, challenge


def build_authorize_url(client_id: str, redirect_uri: str, state: str, code_challenge: str) -> str:
    params = urllib.parse.urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": OAUTH_SCOPES,
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    })
    return f"{GOOGLE_AUTH_URL}?{params}"


def _post_form(url: str, form: dict[str, str], timeout: int = 15) -> dict[str, Any]:
    body = urllib.parse.urlencode(form).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_userinfo_email(access_token: str, userinfo_url: str = GOOGLE_USERINFO_URL) -> str:
    req = urllib.request.Request(
        userinfo_url,
        method="GET",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return str(data.get("email") or "")
    except Exception:
        return ""


def exchange_code_for_tokens(
    paths: SyncPaths,
    code: str,
    redirect_uri: str,
    code_verifier: str,
    token_url: str = GOOGLE_TOKEN_URL,
    userinfo_url: str = GOOGLE_USERINFO_URL,
) -> dict[str, Any]:
    store = load_oauth_store(paths)
    cid = str(store.get("clientId") or "")
    csec = str(store.get("clientSecret") or "")
    if not cid:
        raise RuntimeError("Google OAuth Client ID is not configured")

    form: dict[str, str] = {
        "client_id": cid,
        "code": code,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": code_verifier,
    }
    if csec:
        form["client_secret"] = csec

    tok = _post_form(token_url, form)
    access_token = str(tok.get("access_token") or "")
    if not access_token:
        raise RuntimeError(f"OAuth token exchange failed: {tok}")

    expires_in = int(tok.get("expires_in") or 3600)
    store["accessToken"] = access_token
    if tok.get("refresh_token"):
        store["refreshToken"] = str(tok["refresh_token"])
    store["expiresAt"] = int(time.time()) + expires_in
    store["scope"] = str(tok.get("scope") or OAUTH_SCOPES)
    email = _fetch_userinfo_email(access_token, userinfo_url=userinfo_url)
    if email:
        store["email"] = email
    save_oauth_store(paths, store)
    return oauth_status(paths)


def get_valid_access_token(paths: SyncPaths, token_url: str = GOOGLE_TOKEN_URL) -> str:
    store = load_oauth_store(paths)
    cid = str(store.get("clientId") or "")
    access = str(store.get("accessToken") or "")
    refresh = str(store.get("refreshToken") or "")
    expires_at = int(store.get("expiresAt") or 0)

    if access and time.time() < expires_at - 60:
        return access

    if not cid or not refresh:
        raise RuntimeError("Google Drive OAuth is not authorized. Please sign in first.")

    form: dict[str, str] = {
        "client_id": cid,
        "refresh_token": refresh,
        "grant_type": "refresh_token",
    }
    if store.get("clientSecret"):
        form["client_secret"] = str(store["clientSecret"])

    tok = _post_form(token_url, form)
    new_access = str(tok.get("access_token") or "")
    if not new_access:
        raise RuntimeError("Failed to refresh Google OAuth access token")
    store["accessToken"] = new_access
    store["expiresAt"] = int(time.time()) + int(tok.get("expires_in") or 3600)
    save_oauth_store(paths, store)
    return new_access


class GDriveApiClient:
    """Minimal Google Drive v3 REST API client using Python stdlib urllib."""

    def __init__(
        self,
        paths: SyncPaths,
        api_base: str = "https://www.googleapis.com",
        upload_base: str = "https://www.googleapis.com",
        token_url: str = GOOGLE_TOKEN_URL,
    ) -> None:
        self.paths = paths
        self.api_base = api_base.rstrip("/")
        self.upload_base = upload_base.rstrip("/")
        self.token_url = token_url

    def _headers(self, extra: dict[str, str] | None = None) -> dict[str, str]:
        token = get_valid_access_token(self.paths, token_url=self.token_url)
        hdrs = {"Authorization": f"Bearer {token}"}
        if extra:
            hdrs.update(extra)
        return hdrs

    def _json_req(self, method: str, url: str, body_obj: Any = None, timeout: int = 30) -> Any:
        data = json.dumps(body_obj).encode("utf-8") if body_obj is not None else None
        hdrs = self._headers({"Content-Type": "application/json"} if data is not None else None)
        req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {}

    def list_children(self, folder_id: str) -> dict[str, dict[str, Any]]:
        """Return {name: {id, name, mimeType, modifiedTime}} for non-trashed children."""
        out: dict[str, dict[str, Any]] = {}
        page_token = ""
        while True:
            q = f"'{folder_id}' in parents and trashed = false"
            params: dict[str, str] = {
                "q": q,
                "fields": "nextPageToken,files(id,name,mimeType,modifiedTime)",
                "pageSize": "1000",
            }
            if page_token:
                params["pageToken"] = page_token
            url = f"{self.api_base}/drive/v3/files?{urllib.parse.urlencode(params)}"
            res = self._json_req("GET", url)
            for f in res.get("files") or []:
                out[str(f["name"])] = f
            page_token = str(res.get("nextPageToken") or "")
            if not page_token:
                break
        return out

    def find_or_create_folder(self, name: str, parent_id: str | None = None) -> str:
        safe_name = name.replace("'", "\\'")
        q_parts = [
            f"name = '{safe_name}'",
            "mimeType = 'application/vnd.google-apps.folder'",
            "trashed = false",
        ]
        if parent_id:
            q_parts.append(f"'{parent_id}' in parents")
        params = urllib.parse.urlencode({"q": " and ".join(q_parts), "fields": "files(id,name)"})
        res = self._json_req("GET", f"{self.api_base}/drive/v3/files?{params}")
        files = res.get("files") or []
        if files:
            return str(files[0]["id"])

        meta: dict[str, Any] = {
            "name": name,
            "mimeType": "application/vnd.google-apps.folder",
        }
        if parent_id:
            meta["parents"] = [parent_id]
        created = self._json_req("POST", f"{self.api_base}/drive/v3/files?fields=id", body_obj=meta)
        return str(created["id"])

    def ensure_nested_folder(self, root_id: str, rel_dir: str, folder_cache: dict[str, str] | None = None) -> str:
        clean = rel_dir.strip("/").replace("\\", "/")
        if not clean:
            return root_id
        cache = folder_cache if folder_cache is not None else {}
        if clean in cache:
            return cache[clean]
        cur_id = root_id
        acc = ""
        for seg in [s for s in clean.split("/") if s]:
            acc = f"{acc}/{seg}" if acc else seg
            if acc in cache:
                cur_id = cache[acc]
                continue
            children = self.list_children(cur_id)
            if seg in children and children[seg].get("mimeType") == "application/vnd.google-apps.folder":
                cur_id = str(children[seg]["id"])
            else:
                cur_id = self.find_or_create_folder(seg, parent_id=cur_id)
            cache[acc] = cur_id
        return cur_id

    def download_file(self, file_id: str, dest_path: Path) -> Path:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        url = f"{self.api_base}/drive/v3/files/{urllib.parse.quote(file_id)}?alt=media"
        req = urllib.request.Request(url, method="GET", headers=self._headers())
        tmp = dest_path.with_name(dest_path.name + ".agy-sync.tmp")
        with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as out_f:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                out_f.write(chunk)
        os.replace(tmp, dest_path)
        return dest_path

    def upload_or_update_file(
        self,
        local_path: Path,
        name: str,
        parent_id: str,
        existing_file_id: str | None = None,
    ) -> str:
        content = local_path.read_bytes()
        mime = "application/json" if name.endswith(".json") else "application/gzip"
        if existing_file_id:
            url = f"{self.upload_base}/upload/drive/v3/files/{urllib.parse.quote(existing_file_id)}?uploadType=media&fields=id"
            req = urllib.request.Request(
                url,
                data=content,
                method="PATCH",
                headers=self._headers({"Content-Type": mime}),
            )
            with urllib.request.urlopen(req, timeout=90) as resp:
                return str(json.loads(resp.read().decode("utf-8"))["id"])

        boundary = f"agySyncBoundary{uuid.uuid4().hex}"
        meta_bytes = json.dumps({"name": name, "parents": [parent_id]}).encode("utf-8")
        body = (
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode("utf-8")
            + meta_bytes
            + f"\r\n--{boundary}\r\nContent-Type: {mime}\r\n\r\n".encode("utf-8")
            + content
            + f"\r\n--{boundary}--\r\n".encode("utf-8")
        )
        url = f"{self.upload_base}/upload/drive/v3/files?uploadType=multipart&fields=id"
        req = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers=self._headers({"Content-Type": f"multipart/related; boundary={boundary}"}),
        )
        with urllib.request.urlopen(req, timeout=90) as resp:
            return str(json.loads(resp.read().decode("utf-8"))["id"])


def _resolve_remote_file_id(
    client: GDriveApiClient,
    root_id: str,
    rel_path: str,
    root_children: dict[str, dict[str, Any]],
    folder_cache: dict[str, str],
) -> str | None:
    parts = [p for p in rel_path.replace("\\", "/").split("/") if p]
    if not parts:
        return None
    if len(parts) == 1:
        hit = root_children.get(parts[0])
        return str(hit["id"]) if hit else None
    cur_id = root_id
    for seg in parts[:-1]:
        children = root_children if cur_id == root_id else client.list_children(cur_id)
        hit = children.get(seg)
        if not hit:
            return None
        cur_id = str(hit["id"])
        folder_cache[seg] = cur_id
    leaf_children = client.list_children(cur_id)
    leaf = leaf_children.get(parts[-1])
    return str(leaf["id"]) if leaf else None


def run_direct_gdrive_sync(
    paths: SyncPaths,
    sync_config: dict[str, Any],
    client: GDriveApiClient | None = None,
) -> dict[str, Any]:
    """Run full two-way sync directly against Google Drive REST API v3."""
    update_progress(
        paths,
        transport="gdrive-api",
        stage="connect_remote",
        percent=10,
        detail="Connecting to Google Drive...",
    )
    client = client or GDriveApiClient(paths)
    root_name = str(sync_config.get("driveRootName") or "AntigravitySync")
    root_id = str(sync_config.get("driveRootFolderId") or "").strip()
    if not root_id:
        root_id = client.find_or_create_folder(root_name)
        sync_config["driveRootFolderId"] = root_id
        save_sync_config(paths, sync_config)

    root_children = client.list_children(root_id)
    folder_cache: dict[str, str] = {}
    pull_dir = paths.staging_pull_dir
    pull_dir.mkdir(parents=True, exist_ok=True)

    pull_res: dict[str, Any] | None = None
    if "sync-meta.json" in root_children:
        update_progress(
            paths,
            stage="pull_download",
            percent=22,
            detail="Downloading remote metadata and bundles...",
        )
        client.download_file(str(root_children["sync-meta.json"]["id"]), pull_dir / "sync-meta.json")
        if "conversations-index.json" in root_children:
            client.download_file(
                str(root_children["conversations-index.json"]["id"]),
                pull_dir / "conversations-index.json",
            )
        plan = plan_pull(paths, sync_config)
        for b_name in plan.get("bundlesToDownload") or []:
            if b_name in root_children:
                client.download_file(str(root_children[b_name]["id"]), pull_dir / b_name)

        conv_list = plan.get("conversationsToDownload") or []
        for idx, conv_rel in enumerate(conv_list, start=1):
            fid = _resolve_remote_file_id(client, root_id, conv_rel, root_children, folder_cache)
            if fid:
                update_progress(
                    paths,
                    stage="pull_download",
                    percent=28 + int(12 * idx / max(1, len(conv_list))),
                    detail=f"Downloading conversation {idx}/{len(conv_list)}...",
                )
                client.download_file(fid, pull_dir / conv_rel)

        update_progress(
            paths,
            stage="apply_pull",
            percent=45,
            detail="Applying remote updates locally...",
        )
        pull_res = apply_pull(paths, sync_config, dry_run=False, auto_install_deps=True)
        sync_config = load_sync_config(paths)

    update_progress(
        paths,
        stage="pack_push",
        percent=65,
        detail="Packing local changes for upload...",
    )
    push_plan = prepare_push(paths, sync_config)
    remote_ids: dict[str, str] = dict(sync_config.get("remoteFileIds") or {})
    uploaded_count = 0
    upload_items = push_plan.get("uploadPlan") or []
    total_uploads = max(1, len(upload_items))

    for idx, item in enumerate(upload_items, start=1):
        rel = str(item["remotePath"]).replace("\\", "/")
        local_p = Path(item["localPath"])
        update_progress(
            paths,
            stage="upload_push",
            percent=72 + int(22 * idx / total_uploads),
            detail=f"Uploading {rel} ({idx}/{total_uploads})...",
        )
        if "/" in rel:
            parent_rel, fname = rel.rsplit("/", 1)
            parent_id = client.ensure_nested_folder(root_id, parent_rel, folder_cache=folder_cache)
            existing_id = remote_ids.get(rel)
            if not existing_id:
                kids = client.list_children(parent_id)
                if fname in kids:
                    existing_id = str(kids[fname]["id"])
        else:
            parent_id = root_id
            fname = rel
            existing_id = remote_ids.get(rel) or (str(root_children[fname]["id"]) if fname in root_children else None)

        new_id = client.upload_or_update_file(local_p, fname, parent_id, existing_file_id=existing_id)
        remote_ids[rel] = new_id
        uploaded_count += 1

    update_progress(
        paths,
        stage="upload_push",
        percent=96,
        detail="Finalizing sync metadata...",
    )
    mark_pushed(paths, sync_config, drive_root_folder_id=root_id, remote_file_ids=remote_ids)
    return {
        "ok": True,
        "mode": "gdrive-api",
        "driveRootFolderId": root_id,
        "pull": pull_res,
        "push": {
            "uploadedCount": uploaded_count,
            "conversations": push_plan.get("conversations", {}),
        },
    }
