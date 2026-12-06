"""Public content API of the website CMS (Q-03-T07), mounted at /api/public/v1/."""

from django.urls import path

from . import preview, public

urlpatterns = [
    path("cms/pages/<str:locale>/", public.PublicPageListView.as_view(), name="public-cms-pages"),
    path(
        "cms/pages/<str:locale>/<slug:slug>/",
        public.PublicPageView.as_view(),
        name="public-cms-page",
    ),
    path("cms/blog/<str:locale>/", public.PublicBlogListView.as_view(), name="public-cms-blog"),
    path(
        "cms/blog/<str:locale>/<slug:slug>/",
        public.PublicBlogPostView.as_view(),
        name="public-cms-blog-post",
    ),
    path("cms/faq/<str:locale>/", public.PublicFaqView.as_view(), name="public-cms-faq"),
    # Preview of the latest revision for a signed token (Q-03-T08).
    path("cms/preview/", preview.PreviewPageView.as_view(), name="public-cms-preview"),
]
