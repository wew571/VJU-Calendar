"""Short-lived previews. All access is serialized by the single-worker API lock."""
from copy import deepcopy
from secrets import token_urlsafe
from time import monotonic as now

TTL_SECONDS = 15 * 60
MAX_PENDING = 12
_pending = {}
def _base():
    from database import get_engine
    return get_engine().schedule_base



def invalidate():
    """Any change to the shared input invalidates both kinds of preview."""
    _pending.clear()


def _prune():
    current = now()
    for key, item in list(_pending.items()):
        if item["expires"] <= current:
            del _pending[key]


def register(owner, kind, payload):
    _prune()
    while len(_pending) >= MAX_PENDING:
        del _pending[next(iter(_pending))]
    key = token_urlsafe(24)
    _pending[key] = {"owner": owner, "kind": kind, "payload": payload,
                     "base": _base(), "expires": now() + TTL_SECONDS}
    return {"importId": key, "expiresInSeconds": TTL_SECONDS, "baseRevision": _base()["revision"], "datasetId": _base()["datasetId"]}


def resolve(owner, kind, key):
    _prune()
    if not isinstance(key, str) or not key:
        return None, ("Thiếu mã lượt nhập. Hãy tải file lên để xem trước lại.", 400)
    item = _pending.get(key)
    if not item or item["kind"] != kind or item["base"] != _base():
        return None, ("Lượt nhập đã dùng, hết hạn hoặc dữ liệu đã thay đổi. Hãy xem trước lại.", 409)
    if item["owner"] != owner:
        return None, ("Lượt nhập thuộc tài khoản khác.", 403)
    # Merge, pinning and classification mutate their inputs. Keep retries pristine.
    return deepcopy(item["payload"]), None
