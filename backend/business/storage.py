"""Keeps uploaded photos in the database. Used with an online database such as Supabase."""
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


@deconstructible
class DatabaseStorage(Storage):
    @property
    def files(self):
        from .models import StoredFile  # models are not loaded yet when settings are read
        return StoredFile.objects

    def _save(self, name, content):
        data = b"".join(content.chunks())
        self.files.update_or_create(name=name, defaults={"content": data, "size": len(data)})
        return name

    def _open(self, name, mode="rb"):
        row = self.files.filter(name=name).first()
        if not row:
            raise FileNotFoundError(name)
        return ContentFile(bytes(row.content), name=name)

    def exists(self, name):
        return self.files.filter(name=name).exists()

    def delete(self, name):
        self.files.filter(name=name).delete()

    def size(self, name):
        return self.files.values_list("size", flat=True).get(name=name)

    def url(self, name):
        return f"/media/{name}"
