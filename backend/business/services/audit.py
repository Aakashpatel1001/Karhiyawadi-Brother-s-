import json

from django.core.serializers.json import DjangoJSONEncoder

from ..models import AuditLog

SKIP = {"updated_at", "created_at", "client_key", "warnings"}


def plain(data):
    return json.loads(json.dumps(data, cls=DjangoJSONEncoder, default=str)) if data else {}


def record(user, action, entity, obj_id="", label="", before=None, after=None):
    before, after = plain(before), plain(after)
    if before and after:
        keys = [k for k in after if k not in SKIP and before.get(k) != after.get(k)]
        if not keys:
            return
        changes = {"before": {k: before.get(k) for k in keys}, "after": {k: after[k] for k in keys}}
    else:
        changes = {}
        if before:
            changes["before"] = before
        if after:
            changes["after"] = after
    AuditLog.objects.create(
        user=user if getattr(user, "is_authenticated", False) else None,
        action=action, entity=entity, entity_id=str(obj_id), label=str(label)[:255], changes=changes,
    )
