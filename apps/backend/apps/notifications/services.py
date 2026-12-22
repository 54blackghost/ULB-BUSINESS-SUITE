from .models import Notification


def notify(user, title: str, message: str, *, type: str = Notification.Type.INFO, organization=None,
           link: str = "") -> Notification:
    # Un lien de notification ne peut être qu'un chemin interne (pas de redirection ouverte).
    if link and (not link.startswith("/") or link.startswith("//")):
        link = ""
    return Notification.objects.create(user=user, title=title[:200], message=message[:2000], type=type,
                                       organization=organization, link=link[:300])
