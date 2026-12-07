"""Software-rendering environment shared by every disposable Anki launch (harness and demo)."""

from __future__ import annotations

# Software rendering on every path Anki 26.09.5 can take. `gldriver6=software` in the base makes
# aqt.setupGL pick VideoDriver.Software (QQuickWindow software API, Chromium --disable-gpu); the
# variables below also pin Qt, Chromium and glvnd to software or Mesa paths. This does not guarantee that
# no NVIDIA library or DRM node is touched (Anki loads libGL.so.1; Mesa may use the only DRM device).
SOFTWARE_ENV = {
    "QTWEBENGINE_CHROMIUM_FLAGS": "--disable-gpu",
    "QT_QUICK_BACKEND": "software",
    "ANKI_SOFTWAREOPENGL": "1",
    "LIBGL_ALWAYS_SOFTWARE": "1",
    "__GLX_VENDOR_LIBRARY_NAME": "mesa",
    "__EGL_VENDOR_LIBRARY_FILENAMES": "/usr/share/glvnd/egl_vendor.d/50_mesa.json",
    "VK_DRIVER_FILES": "/usr/share/vulkan/icd.d/lvp_icd.json",
    "VK_ICD_FILENAMES": "/usr/share/vulkan/icd.d/lvp_icd.json",
}
