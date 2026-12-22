"""
ScreenTimeFX — Suivi des tâches et du temps de l'équipe.

Principes (voir ADR-010) :
- le temps est DÉCLARÉ par le collaborateur (minuteur ou saisie) : aucune capture d'écran,
  aucun relevé d'activité, d'applications ou de sites ; aucune donnée n'est collectée à son insu ;
- seul l'auteur d'un temps peut le saisir, le modifier ou le supprimer : un responsable le
  consulte mais ne peut pas le réécrire ;
- au-delà de la fenêtre de verrouillage (paramètre), les temps passés sont figés ;
- un temps n'est jamais rattaché qu'à un projet (et éventuellement une tâche) de la même organisation.
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q

from common.models import TimeStampedModel, UUIDModel

color_validator = RegexValidator(r"^#[0-9a-fA-F]{6}$", "Couleur au format #RRGGBB.")

MAX_DAY_MINUTES = 24 * 60


class ScreenTimeSettings(UUIDModel):
    organization = models.OneToOneField("organizations.Organization", on_delete=models.CASCADE,
                                        related_name="screentimefx_settings")
    # Journée de travail de référence : sert au calcul de la charge (capacité), jamais de sanction.
    workday_minutes = models.PositiveIntegerField(default=480, validators=[MinValueValidator(60),
                                                                           MaxValueValidator(MAX_DAY_MINUTES)])
    # Nombre de jours pendant lesquels un collaborateur peut encore saisir / corriger un temps passé.
    # 0 = pas de verrouillage.
    time_lock_days = models.PositiveIntegerField(default=14, validators=[MaxValueValidator(365)])
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "screentimefx_settings"


class Project(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Actif"
        ARCHIVED = "archived", "Archivé"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="screentimefx_projects")
    name = models.CharField(max_length=150)
    description = models.TextField(max_length=2000, blank=True)
    color = models.CharField(max_length=7, default="#6366f1", validators=[color_validator])
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                              related_name="+")  # responsable du projet
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                   related_name="+")

    class Meta:
        db_table = "screentimefx_projects"
        ordering = ["name"]


class ProjectMember(UUIDModel):
    """Collaborateurs d'un projet : sans `screentimefx.view_all`, on ne voit que ses projets."""

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "screentimefx_project_members"
        constraints = [models.UniqueConstraint(fields=["project", "user"], name="uniq_screentimefx_member")]


class Task(TimeStampedModel):
    class Status(models.TextChoices):
        TODO = "todo", "À faire"
        IN_PROGRESS = "in_progress", "En cours"
        REVIEW = "review", "À valider"
        DONE = "done", "Terminée"

    class Priority(models.TextChoices):
        LOW = "low", "Basse"
        NORMAL = "normal", "Normale"
        HIGH = "high", "Haute"
        URGENT = "urgent", "Urgente"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="screentimefx_tasks")
    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="tasks")
    title = models.CharField(max_length=200)
    description = models.TextField(max_length=5000, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.TODO, db_index=True)
    priority = models.CharField(max_length=8, choices=Priority.choices, default=Priority.NORMAL)
    assignee = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="+")
    due_date = models.DateField(null=True, blank=True, db_index=True)
    estimate_minutes = models.PositiveIntegerField(null=True, blank=True,
                                                   validators=[MinValueValidator(1), MaxValueValidator(100_000)])
    position = models.PositiveIntegerField(default=0)  # ordre dans la colonne du tableau
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="+")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                   related_name="+")

    class Meta:
        db_table = "screentimefx_tasks"
        ordering = ["status", "position", "created_at"]
        indexes = [models.Index(fields=["organization", "assignee", "status"])]


class TaskComment(TimeStampedModel):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    body = models.TextField(max_length=2000)

    class Meta:
        db_table = "screentimefx_task_comments"
        ordering = ["created_at"]


class TimeEntry(TimeStampedModel):
    """
    Temps déclaré. Un minuteur en cours = `started_at` renseigné et `ended_at` vide (minutes = 0) ;
    un seul minuteur en cours par personne et par organisation (contrainte en base).
    """

    class Source(models.TextChoices):
        MANUAL = "manual", "Saisie"
        TIMER = "timer", "Minuteur"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="screentimefx_time_entries")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    project = models.ForeignKey(Project, on_delete=models.PROTECT, related_name="time_entries")
    task = models.ForeignKey(Task, on_delete=models.PROTECT, null=True, blank=True, related_name="time_entries")
    date = models.DateField(db_index=True)
    minutes = models.PositiveIntegerField(default=0)
    note = models.CharField(max_length=500, blank=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.MANUAL)
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "screentimefx_time_entries"
        ordering = ["-date", "-created_at"]
        indexes = [models.Index(fields=["organization", "user", "date"])]
        constraints = [
            models.CheckConstraint(condition=Q(minutes__lte=MAX_DAY_MINUTES), name="screentimefx_minutes_max"),
            models.UniqueConstraint(fields=["organization", "user"],
                                    condition=Q(started_at__isnull=False, ended_at__isnull=True),
                                    name="uniq_screentimefx_running_timer"),
        ]

    @property
    def is_running(self) -> bool:
        return self.started_at is not None and self.ended_at is None
