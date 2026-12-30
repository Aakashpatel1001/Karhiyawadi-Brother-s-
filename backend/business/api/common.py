from datetime import date

from django.db import IntegrityError, transaction
from rest_framework import status, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from ..services import audit
from ..services.numbers import month_start, today


def parse_day(value, name):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValidationError({name: "Enter a valid date."})


def date_range(request, default="month"):
    now = today()
    params = request.query_params
    start = parse_day(params["from"], "from") if params.get("from") else (month_start(now) if default == "month" else now)
    end = parse_day(params["to"], "to") if params.get("to") else now
    if start > end:
        raise ValidationError({"from": "The start date is after the end date."})
    if (end - start).days > 3660:
        raise ValidationError({"from": "Choose a range of 10 years or less."})
    return start, end


def not_future(value):
    if value and value > today():
        raise ValidationError("The date can't be in the future.")
    return value


class AuditedViewSet(viewsets.ModelViewSet):
    """CRUD that writes history and ignores an accidental second submit."""

    entity = ""

    def label(self, obj):
        return str(obj)

    def filter_dates(self, queryset, field="date"):
        params = self.request.query_params
        if params.get("from"):
            queryset = queryset.filter(**{f"{field}__gte": parse_day(params["from"], "from")})
        if params.get("to"):
            queryset = queryset.filter(**{f"{field}__lte": parse_day(params["to"], "to")})
        return queryset

    def snapshot(self, obj):
        return self.get_serializer(self.get_queryset().model.objects.get(pk=obj.pk)).data

    def _already_saved(self, key):
        return self.queryset.model.objects.filter(client_key=key).first() if key else None

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        key = serializer.validated_data.get("client_key")
        existing = self._already_saved(key)
        if existing:
            return Response(self.get_serializer(existing).data)
        try:
            with transaction.atomic():
                obj = self.do_create(serializer)
                data = self.snapshot(obj)
                audit.record(request.user, "created", self.entity, obj.pk, self.label(obj), after=data)
        except IntegrityError:
            existing = self._already_saved(key)
            if existing:
                return Response(self.get_serializer(existing).data)
            raise
        return Response(data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        obj = self.get_object()
        serializer = self.get_serializer(obj, data=request.data, partial=kwargs.pop("partial", False))
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            before = self.snapshot(obj)
            obj = self.do_update(serializer) or obj
            data = self.snapshot(obj)
            audit.record(request.user, "edited", self.entity, obj.pk, self.label(obj), before=before, after=data)
        return Response(data)

    def destroy(self, request, *args, **kwargs):
        obj = self.get_object()
        with transaction.atomic():
            before, pk, label = self.snapshot(obj), obj.pk, self.label(obj)
            self.do_delete(obj)
            audit.record(request.user, "deleted", self.entity, pk, label, before=before)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def do_create(self, serializer):
        return serializer.save()

    def do_update(self, serializer):
        return serializer.save()

    def do_delete(self, obj):
        obj.delete()
