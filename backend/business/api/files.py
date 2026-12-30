from django.http import Http404, HttpResponse, StreamingHttpResponse
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from ..services import audit, exports, reports
from .common import date_range

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def download(content, name, kind):
    response = HttpResponse(content, content_type=kind)
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


class ReportView(APIView):
    def get(self, request, key):
        if key not in reports.REPORTS:
            raise Http404
        start, end = date_range(request)
        report = reports.build(key, start, end)
        name = f"{key}_{start}_to_{end}"
        kind = request.query_params.get("as")
        if kind == "xlsx":
            return download(exports.report_excel(report), f"{name}.xlsx", XLSX)
        if kind == "pdf":
            return download(exports.report_pdf(report), f"{name}.pdf", "application/pdf")
        return Response(report)


class ExportView(APIView):
    def get(self, request):
        audit.record(request.user, "downloaded", "Excel export")
        return download(exports.full_excel(), f"kathiyawadi-brothers-data_{timezone.localdate()}.xlsx", XLSX)


class BackupView(APIView):
    def get(self, request):
        audit.record(request.user, "downloaded", "Backup")
        stamp = timezone.localtime().strftime("%Y-%m-%d_%H%M")
        archive = exports.make_backup()
        # Sent in pieces, because Vercel limits an unstreamed answer to 4.5 MB.
        response = StreamingHttpResponse(iter(lambda: archive.read(64 * 1024), b""), content_type="application/zip")
        response["Content-Disposition"] = f'attachment; filename="kathiyawadi-brothers-backup_{stamp}.zip"'
        return response
