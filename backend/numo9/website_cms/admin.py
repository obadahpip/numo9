"""Django admin of the website CMS (Q-03-T04): pages with a block editor per language, blog posts
and FAQ items.

- **Pages** — the list shows each page's languages and their status; a page's screen has one tab
  per language (English, French). The language editor (``<page>/locale/<locale>/``) holds the
  address, title, search title / description and the **blocks**: one typed form per block
  (``editor.py``), add a block of any type, move blocks up and down, remove a block. **Save** writes
  a new revision every time (``services.save_revision``); **Save and publish** also puts it on the
  site. The status panel publishes the latest version, schedules it for a date and time
  (America/Toronto), cancels a schedule or takes the page off the site. Problems found by the
  block validation service are shown on the block and field they concern; nothing is stored until
  every problem is fixed.
- Pages, revisions and media are never hard-deleted from the admin (append-only history).
- Every screen asks ``access.can_edit`` (platform staff; the content-editor role in Q-03-T11).
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db.models import QuerySet
from django.http import Http404, HttpRequest, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404
from django.template.response import TemplateResponse
from django.urls import URLPattern, path, reverse
from django.utils import timezone
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from numo9.accounts.models import Locale

from . import blocks, editor, media, preview, revisions, seo, services
from .access import can_edit
from .audit import log
from .errors import CmsError
from .models import BlogPost, ContentStatus, FAQItem, MediaAsset, Page, PageLocale
from .sanitise import sanitise_html
from .validation import ContentInvalid

if TYPE_CHECKING:
    _PageAdminBase = admin.ModelAdmin[Page]
    _BlogAdminBase = admin.ModelAdmin[BlogPost]
    _FaqAdminBase = admin.ModelAdmin[FAQItem]
    _MediaAdminBase = admin.ModelAdmin[MediaAsset]
else:
    _PageAdminBase = _BlogAdminBase = _FaqAdminBase = _MediaAdminBase = admin.ModelAdmin

EDITOR_TIME_ZONE = ZoneInfo("America/Toronto")


class CmsAdminMixin:
    """Every CMS screen: ``can_edit`` decides, never Django model permissions; no hard delete."""

    def has_module_permission(self, request: HttpRequest) -> bool:
        return can_edit(request.user)

    def has_view_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return can_edit(request.user)

    def has_add_permission(self, request: HttpRequest, *args: Any) -> bool:
        return can_edit(request.user)

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return can_edit(request.user)

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False


class PageLocaleForm(forms.Form):
    slug = forms.SlugField(
        label=_("Address"),
        max_length=120,
        help_text=_("Lower-case words joined by hyphens: pricing, products-payroll."),
    )
    title = forms.CharField(label=_("Title"), max_length=120)
    meta_title = forms.CharField(
        label=_("Search title"),
        max_length=70,
        required=False,
        help_text=_("70 characters at most; the title when empty."),
    )
    meta_description = forms.CharField(
        label=_("Search description"),
        max_length=300,
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
    )
    note = forms.CharField(
        label=_("What changed (optional)"),
        max_length=200,
        required=False,
        help_text=_("Shown in the page history."),
    )


class ScheduleForm(forms.Form):
    publish_at = forms.DateTimeField(
        label=_("Publish at (Toronto time)"),
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M"],
    )


def _status_label(page_locale: PageLocale | None) -> str:
    if page_locale is None:
        return str(_("Not written"))
    label = str(page_locale.get_status_display())
    if page_locale.published_revision_id and page_locale.has_unpublished_changes:
        label += " · " + str(_("unpublished changes"))
    return label


@admin.register(Page)
class PageAdmin(CmsAdminMixin, _PageAdminBase):
    list_display = ("key", "kind", "english", "french", "search_snippet", "updated_at")
    list_filter = ("kind",)
    search_fields = ("key", "locales__slug", "locales__revisions__title")
    readonly_fields = ("public_id", "created_at", "updated_at")
    fields = ("key", "kind", "public_id", "created_at", "updated_at")
    change_form_template = "admin/website_cms/page/change_form.html"

    def get_queryset(self, request: HttpRequest) -> QuerySet[Page]:
        return (
            super()
            .get_queryset(request)
            .prefetch_related("locales", "locales__latest_revision")
            .distinct()
        )

    def _locale_status(self, page: Page, locale: str) -> str:
        found = next((loc for loc in page.locales.all() if loc.locale == locale), None)
        return _status_label(found)

    @admin.display(description=_("English"))
    def english(self, page: Page) -> str:
        return self._locale_status(page, Locale.EN_CA)

    @admin.display(description=_("French"))
    def french(self, page: Page) -> str:
        return self._locale_status(page, Locale.FR_CA)

    @admin.display(description=_("Search snippet"))
    def search_snippet(self, page: Page) -> str:
        """Per language: ✓, or ⚠ and the number of search title / description problems
        (Q-04-T08); hover for the list."""
        parts = []
        for page_locale in page.locales.all():
            findings = seo.revision_findings(page_locale.latest_revision)
            parts.append(f"{page_locale.locale[:2].upper()} {seo.summary(findings)}")
        return " · ".join(parts) or "—"

    def save_model(self, request: HttpRequest, obj: Page, form: Any, change: bool) -> None:
        if not change and obj.created_by_id is None:
            obj.created_by = request.user  # type: ignore[assignment]
        super().save_model(request, obj, form, change)
        log(
            "cms.page.created" if not change else "cms.page.changed",
            obj,
            user=request.user,
            meta={"kind": obj.kind},
        )

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        # The key names the page in code and imports: fixed once the page exists.
        return (*self.readonly_fields, "key") if obj else self.readonly_fields

    def response_add(self, request: HttpRequest, obj: Page, post_url_continue: Any = None) -> Any:
        return HttpResponseRedirect(self.locale_url(obj, Locale.EN_CA))

    def change_view(
        self,
        request: HttpRequest,
        object_id: str,
        form_url: str = "",
        extra_context: dict[str, Any] | None = None,
    ) -> HttpResponse:
        page = self.get_object(request, object_id)
        context = dict(extra_context or {})
        if page is not None:
            context["cms_languages"] = self.languages(page)
        return super().change_view(request, object_id, form_url, context)

    # ---- the language editor --------------------------------------------------------------

    def get_urls(self) -> list[URLPattern]:
        own = [
            path(
                "<int:page_id>/locale/<str:locale>/",
                self.admin_site.admin_view(self.locale_view),
                name="website_cms_page_locale",
            ),
            path(
                "<int:page_id>/locale/<str:locale>/history/",
                self.admin_site.admin_view(self.revision_history_view),
                name="website_cms_page_history",
            ),
            path(
                "<int:page_id>/locale/<str:locale>/compare/",
                self.admin_site.admin_view(self.compare_view),
                name="website_cms_page_compare",
            ),
            path(
                "<int:page_id>/locale/<str:locale>/rollback/<int:number>/",
                self.admin_site.admin_view(self.rollback_view),
                name="website_cms_page_rollback",
            ),
        ]
        return own + super().get_urls()

    @staticmethod
    def locale_url(page: Page, locale: str) -> str:
        return reverse("admin:website_cms_page_locale", args=[page.pk, locale])

    def _page_locale_or_404(
        self, request: HttpRequest, page_id: int, locale: str
    ) -> tuple[Page, PageLocale]:
        if not can_edit(request.user):
            raise PermissionDenied
        if locale not in Locale.values:
            raise Http404
        page = get_object_or_404(Page, pk=page_id)
        page_locale = services.locale_of(page, locale)
        if page_locale is None:
            raise Http404
        return page, page_locale

    def revision_history_view(
        self, request: HttpRequest, page_id: int, locale: str
    ) -> HttpResponse:
        page, page_locale = self._page_locale_or_404(request, page_id, locale)
        context = self._context(
            request,
            page,
            locale,
            title=gettext("History of “%(page)s” — %(language)s")
            % {"page": page.key, "language": dict(Locale.choices)[locale]},
            revisions=revisions.history(page_locale),
            editor_url=self.locale_url(page, locale),
        )
        return TemplateResponse(request, "admin/website_cms/page/history.html", context)

    def compare_view(self, request: HttpRequest, page_id: int, locale: str) -> HttpResponse:
        page, page_locale = self._page_locale_or_404(request, page_id, locale)
        try:
            newer = revisions.get_revision(page_locale, int(request.GET.get("to", "0")))
            older = revisions.get_revision(
                page_locale, int(request.GET.get("from", str(newer.number - 1)))
            )
        except (CmsError, ValueError) as missing:
            raise Http404 from missing
        context = self._context(
            request,
            page,
            locale,
            title=gettext("Version %(older)s → version %(newer)s")
            % {"older": older.number, "newer": newer.number},
            comparison=revisions.compare(older, newer),
            history_url=reverse("admin:website_cms_page_history", args=[page.pk, locale]),
        )
        return TemplateResponse(request, "admin/website_cms/page/compare.html", context)

    def rollback_view(
        self, request: HttpRequest, page_id: int, locale: str, number: int
    ) -> HttpResponse:
        page, page_locale = self._page_locale_or_404(request, page_id, locale)
        history_url = reverse("admin:website_cms_page_history", args=[page.pk, locale])
        if request.method != "POST":
            return HttpResponseRedirect(history_url)
        try:
            restored = revisions.rollback(page_locale, number, user=request.user)
        except ContentInvalid as invalid:
            messages.error(
                request,
                " ".join(
                    [gettext("This version can't be restored as it is:")]
                    + [p["message"] for p in invalid.as_list()]
                ),
            )
            return HttpResponseRedirect(history_url)
        except CmsError as refused:
            messages.error(request, refused.message)
            return HttpResponseRedirect(history_url)
        messages.success(
            request,
            gettext(
                "Version %(old)s restored as version %(new)s. Publish it to put it on the site."
            )
            % {"old": number, "new": restored.number},
        )
        return HttpResponseRedirect(self.locale_url(page, locale))

    def languages(self, page: Page) -> list[dict[str, Any]]:
        found = {loc.locale: loc for loc in page.locales.all()}
        return [
            {
                "code": code,
                "name": name,
                "url": self.locale_url(page, code),
                "status": _status_label(found.get(code)),
                "slug": found[code].slug if code in found else "",
            }
            for code, name in Locale.choices
        ]

    def _context(self, request: HttpRequest, page: Page, locale: str, **extra: Any) -> Any:
        page_locale = services.locale_of(page, locale)
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": gettext("Edit “%(page)s” — %(language)s")
            % {"page": page.key, "language": dict(Locale.choices)[locale]},
            "page": page,
            "locale": locale,
            "page_locale": page_locale,
            "status_label": _status_label(page_locale),
            "languages": self.languages(page),
            "block_catalogue": blocks.catalogue(),
            "schedule_form": ScheduleForm(),
            "statuses": ContentStatus,
            "time_zone": "America/Toronto",
            "preview_url": preview.preview_url(page_locale)
            if page_locale is not None and page_locale.latest_revision_id
            else "",
            # Search snippet warnings of the latest version (Q-04-T08).
            "seo_findings": seo.revision_findings(
                page_locale.latest_revision if page_locale is not None else None
            ),
        }
        context.update(extra)
        return context

    def _rows_from_revision(self, page_locale: PageLocale | None) -> list[editor.BlockRow]:
        stored = (
            page_locale.latest_revision.blocks
            if page_locale is not None and page_locale.latest_revision is not None
            else []
        )
        return [
            editor.BlockRow(
                n,
                block["type"],
                blocks.block_schema(block["type"])["title"],
                editor.bound_form(block["type"], f"b{n}", initial_values=editor.initial(block)),
            )
            for n, block in enumerate(stored, start=1)
            if block.get("type") in blocks.BLOCK_TYPES
        ]

    def _rows_from_post(self, request: HttpRequest) -> list[editor.BlockRow]:
        prefixes = [p for p in request.POST.get("block_prefixes", "").split(",") if p]
        rows = []
        for prefix in prefixes:
            block_type = request.POST.get(f"{prefix}-type", "")
            if block_type not in blocks.BLOCK_TYPES:
                continue
            form = editor.bound_form(block_type, prefix, data=request.POST)
            form.is_valid()  # every field optional: always valid; cleaned_data for to_block
            rows.append(
                editor.BlockRow(0, block_type, blocks.block_schema(block_type)["title"], form)
            )
        return rows

    @staticmethod
    def _block_of(row: editor.BlockRow) -> dict[str, Any]:
        return editor.to_block(row.block_type, row.form.cleaned_data)

    def _renumber(self, rows: list[editor.BlockRow]) -> list[Any]:
        """Re-prefix the rows in screen order (b1, b2…) with their current values."""
        renumbered = []
        for n, row in enumerate(rows, start=1):
            values = editor.initial(self._block_of(row))
            renumbered.append(
                editor.BlockRow(
                    n,
                    row.block_type,
                    row.title,
                    editor.bound_form(row.block_type, f"b{n}", initial_values=values),
                    row.problems,
                )
            )
        return renumbered

    def locale_view(self, request: HttpRequest, page_id: int, locale: str) -> HttpResponse:
        if not can_edit(request.user):
            raise PermissionDenied
        if locale not in Locale.values:
            raise Http404
        page = get_object_or_404(Page, pk=page_id)
        page_locale = services.locale_of(page, locale)
        if request.method == "POST":
            action = request.POST.get("action", "save")
            if action in ("publish", "schedule", "unschedule", "unpublish"):
                return self._status_action(request, page, locale, page_locale, action)
            return self._editor_post(request, page, locale, action)
        revision = page_locale.latest_revision if page_locale else None
        header = PageLocaleForm(
            initial={
                "slug": page_locale.slug if page_locale else "",
                "title": revision.title if revision else "",
                "meta_title": revision.meta_title if revision else "",
                "meta_description": revision.meta_description if revision else "",
            }
        )
        rows = self._rows_from_revision(page_locale)
        return TemplateResponse(
            request,
            "admin/website_cms/page/locale_editor.html",
            self._context(request, page, locale, header=header, rows=rows, revision=revision),
        )

    def _editor_post(
        self, request: HttpRequest, page: Page, locale: str, action: str
    ) -> HttpResponse:
        header = PageLocaleForm(request.POST)
        rows = [r for r in self._rows_from_post(request) if not r.form.cleaned_data.get("delete")]
        problems: list[str] = []
        if action == "add":
            block_type = request.POST.get("add_type", "")
            if block_type in blocks.BLOCK_TYPES:
                taken = {r.form.cleaned_data.get("id", "") for r in rows}
                block = {
                    "id": editor.new_block_id(block_type, taken),
                    "type": block_type,
                    "data": editor.defaults(block_type),
                }
                form = editor.bound_form(block_type, "new", initial_values=editor.initial(block))
                form.cleaned_data = editor.initial(block)
                rows.append(
                    editor.BlockRow(0, block_type, blocks.block_schema(block_type)["title"], form)
                )
        elif action.startswith("move:"):
            _, index_text, direction = (action.split(":") + ["", ""])[:3]
            index = int(index_text) - 1 if index_text.isdigit() else -1
            other = index - 1 if direction == "up" else index + 1
            if 0 <= index < len(rows) and 0 <= other < len(rows):
                rows[index], rows[other] = rows[other], rows[index]
        elif action in ("save", "save_publish"):
            saved = self._save(request, page, locale, header, rows, action, problems)
            if saved is not None:
                return saved
        rows = self._renumber(rows)
        if problems:
            self._attach(rows, problems)
        page_locale = services.locale_of(page, locale)
        return TemplateResponse(
            request,
            "admin/website_cms/page/locale_editor.html",
            self._context(
                request,
                page,
                locale,
                header=header,
                rows=rows,
                revision=page_locale.latest_revision if page_locale else None,
                unsaved=True,
            ),
        )

    def _attach(self, rows: list[editor.BlockRow], problems: list[Any]) -> None:
        for problem in problems:
            if isinstance(problem, dict) and problem.get("block"):
                index = int(problem["block"]) - 1
                if 0 <= index < len(rows):
                    rows[index].problems.append(problem)

    def _save(
        self,
        request: HttpRequest,
        page: Page,
        locale: str,
        header: PageLocaleForm,
        rows: list[editor.BlockRow],
        action: str,
        problems: list[Any],
    ) -> HttpResponse | None:
        if not header.is_valid():
            messages.error(request, gettext("Review the address and title, then save again."))
            return None
        data = header.cleaned_data
        try:
            revision = services.save_revision(
                page,
                locale,
                slug=data["slug"],
                title=data["title"],
                meta_title=data["meta_title"],
                meta_description=data["meta_description"],
                note=data["note"],
                blocks=[self._block_of(r) for r in rows],
                user=request.user,
            )
        except ContentInvalid as invalid:
            problems.extend(invalid.as_list())
            general = [p["message"] for p in invalid.as_list() if not p.get("block")]
            messages.error(
                request,
                " ".join(
                    [gettext("Nothing was saved: fix the problems shown on the blocks."), *general]
                ),
            )
            return None
        except CmsError as refused:
            messages.error(request, refused.message)
            return None
        messages.success(
            request, gettext("Version %(number)s saved.") % {"number": revision.number}
        )
        if action == "save_publish":
            services.publish(revision.page_locale, user=request.user)
            messages.success(
                request,
                gettext("Published: the site shows version %(number)s.")
                % {"number": revision.number},
            )
        return HttpResponseRedirect(self.locale_url(page, locale))

    def _status_action(
        self,
        request: HttpRequest,
        page: Page,
        locale: str,
        page_locale: PageLocale | None,
        action: str,
    ) -> HttpResponse:
        if page_locale is None:
            messages.error(request, gettext("Save the page before publishing it."))
            return HttpResponseRedirect(self.locale_url(page, locale))
        try:
            if action == "publish":
                done = services.publish(page_locale, user=request.user)
                messages.success(
                    request,
                    gettext("Published: the site shows version %(number)s.")
                    % {"number": done.published_revision.number if done.published_revision else ""},
                )
            elif action == "schedule":
                form = ScheduleForm(request.POST)
                if not form.is_valid():
                    messages.error(request, gettext("Choose a date and time to publish."))
                    return HttpResponseRedirect(self.locale_url(page, locale))
                at: dt.datetime = form.cleaned_data["publish_at"]
                if timezone.is_naive(at):
                    at = at.replace(tzinfo=EDITOR_TIME_ZONE)
                services.schedule(page_locale, at, user=request.user)
                local = at.astimezone(EDITOR_TIME_ZONE).strftime("%Y-%m-%d %H:%M")
                messages.success(
                    request,
                    gettext("Scheduled: the latest version goes live on %(when)s (Toronto time).")
                    % {"when": local},
                )
            elif action == "unschedule":
                services.unschedule(page_locale, user=request.user)
                messages.success(request, gettext("The schedule is cancelled."))
            else:
                services.unpublish(page_locale, user=request.user)
                messages.success(request, gettext("The page is off the site. Its history is kept."))
        except CmsError as refused:
            messages.error(request, refused.message)
        return HttpResponseRedirect(self.locale_url(page, locale))


# ---- blog posts and FAQ items --------------------------------------------------------------


class _SanitisedForm(forms.ModelForm):  # type: ignore[type-arg]
    rich_fields: tuple[str, ...] = ()

    def clean(self) -> dict[str, Any]:
        cleaned: dict[str, Any] = super().clean() or {}
        for name in self.rich_fields:
            if cleaned.get(name):
                cleaned[name] = sanitise_html(cleaned[name])
        status, publish_at = cleaned.get("status"), cleaned.get("publish_at")
        if status == ContentStatus.SCHEDULED and not publish_at:
            self.add_error("publish_at", gettext("Choose when to publish."))
        return cleaned


class BlogPostForm(_SanitisedForm):
    rich_fields = ("body",)

    class Meta:
        model = BlogPost
        fields = (
            "locale",
            "slug",
            "title",
            "excerpt",
            "body",
            "cover",
            "author_name",
            "topic",
            "meta_description",
            "status",
            "publish_at",
            "translation_key",
        )


class FAQItemForm(_SanitisedForm):
    rich_fields = ("answer",)

    class Meta:
        model = FAQItem
        fields = ("locale", "topic", "question", "answer", "position", "status", "translation_key")


@admin.register(BlogPost)
class BlogPostAdmin(CmsAdminMixin, _BlogAdminBase):
    form = BlogPostForm
    list_display = ("title", "locale", "status", "search_snippet", "published_at", "publish_at")
    list_filter = ("locale", "status", "topic")
    search_fields = ("title", "slug", "excerpt")
    prepopulated_fields = {"slug": ("title",)}  # noqa: RUF012 — Django admin option

    @admin.display(description=_("Search snippet"))
    def search_snippet(self, post: BlogPost) -> str:
        """✓ or ⚠ n: title and search description lengths (Q-04-T08); a post's title is its
        search title."""
        findings = seo.snippet_findings(post.title, post.title, post.meta_description)
        problems = [f for f in findings if f.code != "seo.title_missing"]
        return seo.summary(problems) + (
            " — " + "; ".join(f.message for f in problems) if problems else ""
        )

    def save_model(self, request: HttpRequest, obj: BlogPost, form: Any, change: bool) -> None:
        if not change and obj.created_by_id is None:
            obj.created_by = request.user  # type: ignore[assignment]
        if obj.status == ContentStatus.PUBLISHED and obj.published_at is None:
            obj.published_at = timezone.now()
        was_live = change and "status" in form.initial and form.initial["status"] == "published"
        super().save_model(request, obj, form, change)
        log("cms.blog.saved", obj, user=request.user, meta={"status": obj.status})
        if obj.status == ContentStatus.PUBLISHED or was_live:
            services.notify_blog(obj, "published" if obj.status == "published" else "withdrawn")


@admin.register(FAQItem)
class FAQItemAdmin(CmsAdminMixin, _FaqAdminBase):
    form = FAQItemForm
    list_display = ("question", "locale", "topic", "position", "status")
    list_filter = ("locale", "topic", "status")
    list_editable = ("position",)
    search_fields = ("question",)

    def save_model(self, request: HttpRequest, obj: FAQItem, form: Any, change: bool) -> None:
        super().save_model(request, obj, form, change)
        log("cms.faq.saved", obj, user=request.user, meta={"status": obj.status})


# ---- media library (Q-03-T10) --------------------------------------------------------------


class MediaUploadForm(forms.ModelForm):  # type: ignore[type-arg]
    """Upload: the image and its alt text — refused without English alt text."""

    image = forms.FileField(label=_("Image"), help_text=_("PNG, JPEG, WebP or GIF, 10 MB at most."))

    class Meta:
        model = MediaAsset
        fields = ("alt_text_en", "alt_text_fr")

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)
        self.fields["alt_text_en"].required = False  # the media service names the problem
        self.uploaded: MediaAsset | None = None

    def clean(self) -> dict[str, Any]:
        cleaned: dict[str, Any] = super().clean() or {}
        upload = cleaned.get("image")
        if upload is None:
            return cleaned
        try:
            self.uploaded = media.upload(
                upload.read(),
                upload.name or "image",
                alt_text_en=cleaned.get("alt_text_en") or "",
                alt_text_fr=cleaned.get("alt_text_fr") or "",
                user=self.user,
            )
        except CmsError as refused:
            field = "alt_text_en" if refused.code == "cms.media.alt_required" else "image"
            self.add_error(field, refused.message)
        return cleaned


@admin.register(MediaAsset)
class MediaAssetAdmin(CmsAdminMixin, _MediaAdminBase):
    list_display = ("filename", "alt_text_en", "dimensions", "created_at", "archived_at")
    list_filter = ("content_type",)
    search_fields = ("filename", "alt_text_en", "alt_text_fr")
    actions = ("archive_selected",)

    @admin.display(description=_("Size (px)"))
    def dimensions(self, asset: MediaAsset) -> str:
        return f"{asset.width} × {asset.height}"

    def get_form(
        self, request: HttpRequest, obj: Any = None, change: bool = False, **kwargs: Any
    ) -> Any:
        if obj is not None:
            return super().get_form(request, obj, change, fields=("alt_text_en", "alt_text_fr"))
        user = request.user

        class Bound(MediaUploadForm):
            def __init__(self, *args: Any, **kw: Any) -> None:
                super().__init__(*args, user=user, **kw)

        return Bound

    def get_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        if obj is None:
            return ("image", "alt_text_en", "alt_text_fr")
        return (
            "alt_text_en",
            "alt_text_fr",
            "filename",
            "content_type",
            "size",
            "width",
            "height",
            "renditions",
            "created_at",
            "archived_at",
        )

    def get_readonly_fields(self, request: HttpRequest, obj: Any = None) -> Any:
        if obj is None:
            return ()
        return (
            "filename",
            "content_type",
            "size",
            "width",
            "height",
            "renditions",
            "created_at",
            "archived_at",
        )

    def save_form(self, request: HttpRequest, form: Any, change: bool) -> Any:
        if not change:
            return form.uploaded  # the upload form already stored the image and its row
        return super().save_form(request, form, change)

    def save_model(self, request: HttpRequest, obj: MediaAsset, form: Any, change: bool) -> None:
        if change:
            before = {k: form.initial.get(k, "") for k in ("alt_text_en", "alt_text_fr")}
            super().save_model(request, obj, form, change)
            changed = {k: [v, getattr(obj, k)] for k, v in before.items() if v != getattr(obj, k)}
            log("cms.media.updated", obj, user=request.user, changes=changed)

    def save_related(self, request: HttpRequest, form: Any, formsets: Any, change: bool) -> None:
        if change:
            super().save_related(request, form, formsets, change)

    def get_actions(self, request: HttpRequest, *args: Any, **kwargs: Any) -> Any:
        found = super().get_actions(request, *args, **kwargs)
        found.pop("delete_selected", None)
        return found

    @admin.action(description=_("Archive selected images (kept, no longer offered)"))
    def archive_selected(self, request: HttpRequest, queryset: QuerySet[MediaAsset]) -> None:
        for asset in queryset.filter(archived_at__isnull=True):
            asset.archived_at = timezone.now()
            asset.save(update_fields=["archived_at"])
            log("cms.media.archived", asset, user=request.user)
