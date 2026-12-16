// Usage: occt-font-configs [library [sysroot]]
// Load through TKService by default. Direct loads must survive a change of
// working directory before the first Fontconfig lookup.
#include <dlfcn.h>
#include <fontconfig/fontconfig.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static void *require(void *ptr)
{
    if (!ptr) {
        const char *error = dlerror();
        fprintf(stderr, "Fontconfig probe: %s\n", error ? error : "library not loaded");
        exit(1);
    }
    return ptr;
}

int main(int argc, char **argv)
{
    void *fc;
    if (argc == 1) {
        require(dlopen("./sdk/lib/libTKService.so", RTLD_NOW));
        fc = require(dlopen("./sdk/lib/libfontconfig.so.1", RTLD_NOW | RTLD_NOLOAD));
    } else {
        fc = require(dlopen(argv[1], RTLD_NOW));
        if (chdir("sdk/bin") != 0) {
            perror("chdir sdk/bin");
            return 1;
        }
    }

    // Resolve the API from this handle so linking the probe cannot preload it.
    __typeof__(&FcConfigGetConfigFiles) files = require(dlsym(fc, "FcConfigGetConfigFiles"));
    __typeof__(&FcStrListNext) next = require(dlsym(fc, "FcStrListNext"));
    __typeof__(&FcStrListDone) done = require(dlsym(fc, "FcStrListDone"));
    if (argc == 3) {
        // Same initialization order as fc-cache --sysroot.
        __typeof__(&FcConfigSetSysRoot) set_root = require(dlsym(fc, "FcConfigSetSysRoot"));
        set_root(NULL, (const FcChar8 *)argv[2]);
    }

    FcStrList *list = files(NULL);
    if (!list) {
        fputs("Cannot read OCCT's Fontconfig file list\n", stderr);
        return 1;
    }
    const FcChar8 *path;
    while ((path = next(list)))
        puts((const char *)path);
    done(list);
    return 0;
}
