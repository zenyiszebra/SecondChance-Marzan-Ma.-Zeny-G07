from .models import AuditLog


def log_action(user, action, object_type, object_repr, inmate=None, detail=''):
    """Write one audit entry. Call it inside the same transaction as the change itself,
    so a change and its history entry are saved together or not at all."""
    return AuditLog.objects.create(
        user=user,
        username=user.username,
        action=action,
        object_type=object_type,
        object_repr=str(object_repr)[:200],
        detail=detail[:255],
        inmate=inmate,
    )
