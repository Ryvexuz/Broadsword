// Usage: occt-font-configs [library [sysroot [second-sysroot]]]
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

// Changing a root affects future lookups without reparsing existing files.
static void print_default(void *fc, FcConfig *config)
{
    __typeof__(&FcConfigGetFilename) filename = require(dlsym(fc, "FcConfigGetFilename"));
    __typeof__(&FcStrFree) release = require(dlsym(fc, "FcStrFree"));
    FcChar8 *path = filename(config, NULL);
    if (!path) {
        fputs("Cannot resolve default Fontconfig filename\n", stderr);
        exit(1);
    }
    puts((const char *)path);
    release(path);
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
    __typeof__(&FcConfigSetSysRoot) set_root = require(dlsym(fc, "FcConfigSetSysRoot"));
    if (argc == 4) {
        __typeof__(&FcConfigCreate) create = require(dlsym(fc, "FcConfigCreate"));
        __typeof__(&FcConfigDestroy) destroy = require(dlsym(fc, "FcConfigDestroy"));
        FcConfig *first = require(create());
        FcConfig *second = require(create());
        set_root(first, (const FcChar8 *)argv[2]);
        set_root(second, (const FcChar8 *)argv[3]);
        print_default(fc, first);
        print_default(fc, second);
        set_root(first, NULL);
        print_default(fc, first);
        print_default(fc, second);
        destroy(first);
        destroy(second);
        return 0;
    }
    if (argc == 3) {
        // Same initialization order as fc-cache --sysroot.
        set_root(NULL, (const FcChar8 *)argv[2]);
    }

    __typeof__(&FcConfigGetConfigFiles) files = require(dlsym(fc, "FcConfigGetConfigFiles"));
    __typeof__(&FcStrListNext) next = require(dlsym(fc, "FcStrListNext"));
    __typeof__(&FcStrListDone) done = require(dlsym(fc, "FcStrListDone"));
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
