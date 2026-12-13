/* Phoc compatibility for the Pixel's older msm_drm driver and one DSI panel. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <string.h>
#include <xf86drm.h>
#include <xf86drmMode.h>

typedef void (*flip_handler)(int, unsigned int, unsigned int, unsigned int,
                             unsigned int, void *);
static _Thread_local flip_handler original_flip;

static int is_pixel_drm(int fd)
{
    drmVersionPtr version = drmGetVersion(fd);
    int match = version && version->name && !strcmp(version->name, "msm_drm");
    if (version)
        drmFreeVersion(version);
    return match;
}

static uint32_t panel_crtc(int fd)
{
    drmModeResPtr resources = drmModeGetResources(fd);
    uint32_t candidate = 0;
    unsigned int panels = 0;
    if (!resources)
        return 0;
    for (int i = 0; i < resources->count_connectors; ++i) {
        drmModeConnectorPtr connector = drmModeGetConnectorCurrent(
            fd, resources->connectors[i]);
        if (!connector)
            continue;
        if (connector->connection == DRM_MODE_CONNECTED) {
            if (connector->connector_type != DRM_MODE_CONNECTOR_DSI) {
                drmModeFreeConnector(connector);
                drmModeFreeResources(resources);
                return 0;
            }
            ++panels;
            drmModeEncoderPtr encoder = connector->encoder_id
                ? drmModeGetEncoder(fd, connector->encoder_id) : NULL;
            if (encoder) {
                candidate = encoder->crtc_id;
                drmModeFreeEncoder(encoder);
            }
        }
        drmModeFreeConnector(connector);
    }
    if (panels == 1 && !candidate) {
        unsigned int active = 0;
        for (int i = 0; i < resources->count_crtcs; ++i) {
            drmModeCrtcPtr crtc = drmModeGetCrtc(fd, resources->crtcs[i]);
            if (crtc && crtc->mode_valid) {
                ++active;
                candidate = crtc->crtc_id;
            }
            if (crtc)
                drmModeFreeCrtc(crtc);
        }
        if (active != 1)
            candidate = 0;
    }
    drmModeFreeResources(resources);
    return panels == 1 ? candidate : 0;
}

int drmGetCap(int fd, uint64_t capability, uint64_t *value)
{
    int (*real_get_cap)(int, uint64_t, uint64_t *) =
        dlsym(RTLD_NEXT, "drmGetCap");
    int rc = real_get_cap(fd, capability, value);
    if (capability == DRM_CAP_CRTC_IN_VBLANK_EVENT &&
        (rc || !*value) && is_pixel_drm(fd)) {
        *value = 1;
        return 0;
    }
    return rc;
}

static void fix_flip(int fd, unsigned int frame, unsigned int seconds,
                     unsigned int microseconds, unsigned int crtc, void *data)
{
    if (!crtc)
        crtc = panel_crtc(fd);
    original_flip(fd, frame, seconds, microseconds, crtc, data);
}

int drmHandleEvent(int fd, drmEventContextPtr context)
{
    int (*real_handle_event)(int, drmEventContextPtr) =
        dlsym(RTLD_NEXT, "drmHandleEvent");
    if (!context || context->version < 3 || !context->page_flip_handler2 ||
        !is_pixel_drm(fd))
        return real_handle_event(fd, context);
    drmEventContext adjusted = *context;
    flip_handler previous = original_flip;
    original_flip = context->page_flip_handler2;
    adjusted.page_flip_handler2 = fix_flip;
    int rc = real_handle_event(fd, &adjusted);
    original_flip = previous;
    return rc;
}
