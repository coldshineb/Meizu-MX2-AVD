#include <dlfcn.h>
#include <android/log.h>
#include <elf.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#define LOG_TAG "houdini_hook"
#define ALOGI(...) __android_log_print(ANDROID_LOG_INFO,  LOG_TAG, __VA_ARGS__)
#define ALOGE(...) __android_log_print(ANDROID_LOG_ERROR, LOG_TAG, __VA_ARGS__)

#define HOUDINI_PATH "/system/lib/libhoudini.so"

extern "C" void* gHoudiniHook;
extern const char* dvmGetMethodShorty(void*);

typedef int   (*HOUDINI_INIT)(void*);
typedef void* (*HOUDINI_DLOPEN)(const char*, int);
typedef void* (*HOUDINI_DLSYM)(void*, const char*);
typedef int   (*HOUDINI_NATIVE_HELPER)(bool, void*, unsigned char,
        void*, unsigned int, const unsigned char*, const void **);
typedef bool  (*HOUDINI_NEEDED)(void*);
typedef int   (*HOUDINI_CREATE_ACTIVITY)(void*, void*, void*, void*, size_t);

struct houdiniHook {
    void*                       handle;
    HOUDINI_INIT                dvm2hdInit;
    HOUDINI_DLOPEN              dvm2hdDlopen;
    HOUDINI_DLSYM               dvm2hdDlsym;
    HOUDINI_NATIVE_HELPER       dvm2hdNativeMethodHelper;
    HOUDINI_NEEDED              dvm2hdNeeded;
    HOUDINI_CREATE_ACTIVITY     androidrt2hdCreateActivity;
};

static struct houdiniHook *gHoudini = NULL;

static bool houdiniHookInit() {
    if (gHoudiniHook) {
        gHoudini = (struct houdiniHook*)gHoudiniHook;
        return true;
    }
    if (gHoudini) return true;

    struct dvm2hdEnv {
        void* logger;
        void* getShorty;
    } env;
    env.logger = (void*)__android_log_print;
    env.getShorty = (void*)dvmGetMethodShorty;

    struct houdiniHook* h = (struct houdiniHook*)calloc(1, sizeof(struct houdiniHook));
    if (!h) {
        ALOGE("libhoudini memory allocation failed!");
        return false;
    }

    void* handle = dlopen(HOUDINI_PATH, RTLD_NOW);
    if (!handle) {
        ALOGE("dlopen %s failed: %s", HOUDINI_PATH, dlerror());
        free(h);
        return false;
    }
    h->handle = handle;
    h->dvm2hdInit = (HOUDINI_INIT)dlsym(handle, "dvm2hdInit");
    if (!h->dvm2hdInit) {
        ALOGE("Cannot find dvm2hdInit: %s", dlerror());
        free(h);
        return false;
    }
    if (!h->dvm2hdInit((void*)&env)) {
        ALOGE("libhoudini dvm2hdInit failed!");
        free(h);
        return false;
    }

    h->dvm2hdDlopen = (HOUDINI_DLOPEN)dlsym(handle, "dvm2hdDlopen");
    h->dvm2hdDlsym = (HOUDINI_DLSYM)dlsym(handle, "dvm2hdDlsym");
    h->dvm2hdNeeded = (HOUDINI_NEEDED)dlsym(handle, "dvm2hdNeeded");
    h->dvm2hdNativeMethodHelper = (HOUDINI_NATIVE_HELPER)dlsym(handle, "dvm2hdNativeMethodHelper");
    h->androidrt2hdCreateActivity = (HOUDINI_CREATE_ACTIVITY)dlsym(handle, "androidrt2hdCreateActivity");
    if (!h->dvm2hdDlopen || !h->dvm2hdDlsym || !h->dvm2hdNeeded ||
        !h->dvm2hdNativeMethodHelper || !h->androidrt2hdCreateActivity) {
        ALOGE("Missing libhoudini symbol: %s", dlerror());
        free(h);
        return false;
    }
    gHoudini = h;
    gHoudiniHook = (void*)h;
    ALOGI("Initialized libhoudini successfully (shorty=%p)", (void*)dvmGetMethodShorty);
    return true;
}

static bool isABI2LibValid(const char *filename) {
    int fd = open(filename, O_RDONLY);
    if (fd == -1) return false;
    unsigned char header[64];
    ssize_t n = read(fd, header, sizeof(header));
    close(fd);
    if (n < (ssize_t)sizeof(Elf32_Ehdr)) return false;
    Elf32_Ehdr *hdr = (Elf32_Ehdr*)header;
    return (hdr->e_ident[0] == 0x7f && hdr->e_ident[1] == 'E' &&
            hdr->e_ident[2] == 'L'  && hdr->e_ident[3] == 'F' &&
            hdr->e_machine == EM_ARM);
}

namespace houdini {

bool hookCheckMethod(void *fnPtr) {
    if (!gHoudini) {
        gHoudini = (struct houdiniHook*)gHoudiniHook;
    }
    return gHoudini && gHoudini->dvm2hdNeeded(fnPtr);
}

void dvmHookPlatformInvoke(void* pEnv, void* clazz, int argInfo, int argc,
    const int* argv, const char* shorty, void* func, void* pReturn) {
    (void)argInfo;
    const int kMaxArgs = argc + 2;
    unsigned char types[kMaxArgs + 1];
    void* values[kMaxArgs];
    types[0] = 'L';
    values[0] = &pEnv;
    types[1] = 'L';
    if (clazz != NULL) {
        values[1] = &clazz;
    } else {
        values[1] = (void*)argv++;
    }
    int dstArg = 2;
    char retType = *shorty;
    char sigByte;
    while ((sigByte = *++shorty) != '\0') {
        types[dstArg] = (unsigned char)sigByte;
        values[dstArg++] = (void*)argv++;
        if (sigByte == 'D' || sigByte == 'J') argv++;
    }
    types[dstArg] = '\0';
    if (gHoudini) {
        gHoudini->dvm2hdNativeMethodHelper(false, func, (unsigned char)retType,
            pReturn, (unsigned int)dstArg, types, (const void**)values);
    } else {
        ALOGE("Houdini has not been initialized!");
    }
}

void* hookDlopen(const char *filename, int flag, bool* useHoudini) {
    void *handle = dlopen(filename, flag);
    *useHoudini = false;
    if (handle != NULL) return handle;
    if (!isABI2LibValid(filename)) return NULL;
    if (houdiniHookInit()) {
        *useHoudini = true;
        void* h = gHoudini->dvm2hdDlopen(filename, flag);
        ALOGI("dvm2hdDlopen(%s) => %p", filename, h);
        return h;
    }
    return NULL;
}

void* hookDlsym(bool useHoudini, void* handle, const char* symbol) {
    if (useHoudini) {
        return gHoudini ? gHoudini->dvm2hdDlsym(handle, symbol) : NULL;
    }
    return dlsym(handle, symbol);
}

typedef int (*OnLoadFunc)(void*, void*);
int hookJniOnload(bool useHoudini, void* func, void* jniVm, void* arg) {
    (void)arg;
    if (useHoudini) {
        int version = 0;
        const void* argv[] = {jniVm, NULL};
        if (gHoudini) {
            gHoudini->dvm2hdNativeMethodHelper(true, func, 'I', (void*)&version, 2, NULL, argv);
        }
        return version;
    }
    return (*(OnLoadFunc)func)(jniVm, NULL);
}

typedef void (*CreateActivityFunc)(void*, void*, size_t);
void hookCreateActivity(bool useHoudini, void* createActivityFunc, void* activity,
        void* houdiniActivity, void* savedState, size_t savedStateSize) {
    if (useHoudini) {
        if (gHoudini) {
            gHoudini->androidrt2hdCreateActivity(createActivityFunc, activity,
                houdiniActivity, savedState, savedStateSize);
        }
    } else {
        (*(CreateActivityFunc)createActivityFunc)(activity, savedState, savedStateSize);
    }
}

} // namespace houdini

// --- Runtime NativeActivity hook for x86-19 libandroid_runtime.so ---
static bool s_na_use_houdini = false;
static bool s_na_patched = false;

static void* na_dlopen(const char* filename, int flag) {
    bool uh = false;
    void* h = houdini::hookDlopen(filename, flag, &uh);
    s_na_use_houdini = uh;
    ALOGI("NativeActivity dlopen(%s) => %p (houdini=%d)", filename ? filename : "(null)", h, uh ? 1 : 0);
    return h;
}

static void* na_dlsym(void* handle, const char* symbol) {
    void* fn = houdini::hookDlsym(s_na_use_houdini, handle, symbol);
    ALOGI("NativeActivity dlsym(%p, %s) => %p (houdini=%d)", handle, symbol ? symbol : "(null)", fn, s_na_use_houdini ? 1 : 0);
    return fn;
}

extern "C" __attribute__((visibility("hidden"), used)) void na_create_activity_inner(void* code, void* savedState, size_t savedStateSize) {
    void* createFunc = *(void**)((char*)code + 0x6c);
    if (s_na_use_houdini) {
        void* ha = malloc(0x28);
        memcpy(ha, code, 0x28);
        ALOGI("NativeActivity hookCreateActivity(code=%p, ha=%p, fn=%p, sz=%u)",
              code, ha, createFunc, (unsigned)savedStateSize);
        houdini::hookCreateActivity(true, createFunc, code, ha, savedState, savedStateSize);
    } else {
        ((void (*)(void*, void*, size_t))createFunc)(code, savedState, savedStateSize);
    }
}

static void __attribute__((naked)) na_create_activity_stub() {
    __asm__ __volatile__(
        "movl %esi, 4(%esp)\n\t"
        "jmp na_create_activity_inner\n\t"
    );
}

static uintptr_t find_lib_base(const char* target) {
    FILE* fp = fopen("/proc/self/maps", "r");
    if (!fp) return 0;
    char line[512];
    uintptr_t base = 0;
    while (fgets(line, sizeof(line), fp)) {
        if (strstr(line, target) && strstr(line, "r-xp")) {
            unsigned long start = 0, offset = 0;
            if (sscanf(line, "%lx-%*lx %*4s %lx", &start, &offset) == 2 && offset == 0) {
                base = (uintptr_t)start;
                break;
            }
        }
    }
    fclose(fp);
    return base;
}

static void patch_call5(uintptr_t site, void* target, const uint8_t* expected) {
    uint8_t* p = (uint8_t*)site;
    if (memcmp(p, expected, 5) != 0) {
        ALOGE("Unexpected bytes at %p (skip patch)", p);
        return;
    }
    uintptr_t pg = site & ~(uintptr_t)0xfff;
    if (mprotect((void*)pg, 0x2000, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) {
        ALOGE("mprotect RWX failed at %p", (void*)pg);
        return;
    }
    int32_t rel = (int32_t)((uintptr_t)target - (site + 5));
    p[0] = 0xe8;
    memcpy(p + 1, &rel, 4);
    mprotect((void*)pg, 0x2000, PROT_READ | PROT_EXEC);
}

static void patch_call6(uintptr_t site, void* target, const uint8_t* expected) {
    uint8_t* p = (uint8_t*)site;
    if (memcmp(p, expected, 6) != 0) {
        ALOGE("Unexpected bytes6 at %p (skip patch)", p);
        return;
    }
    uintptr_t pg = site & ~(uintptr_t)0xfff;
    if (mprotect((void*)pg, 0x2000, PROT_READ | PROT_WRITE | PROT_EXEC) != 0) {
        ALOGE("mprotect RWX failed at %p", (void*)pg);
        return;
    }
    int32_t rel = (int32_t)((uintptr_t)target - (site + 5));
    p[0] = 0xe8;
    memcpy(p + 1, &rel, 4);
    p[5] = 0x90; // nop
    mprotect((void*)pg, 0x2000, PROT_READ | PROT_EXEC);
}

static void __attribute__((constructor)) install_native_activity_hook() {
    if (s_na_patched) return;
    uintptr_t base = find_lib_base("/system/lib/libandroid_runtime.so");
    if (!base) {
        ALOGE("Could not find libandroid_runtime.so base");
        return;
    }
    static const uint8_t exp_dlopen[5]  = {0xe8, 0xab, 0x15, 0xfe, 0xff};
    static const uint8_t exp_dlsym[5]   = {0xe8, 0x65, 0x15, 0xfe, 0xff};
    static const uint8_t exp_create[6]  = {0x89, 0x34, 0x24, 0xff, 0x56, 0x6c};
    patch_call5(base + 0x64a00, (void*)na_dlopen, exp_dlopen);
    patch_call5(base + 0x64a56, (void*)na_dlsym, exp_dlsym);
    patch_call6(base + 0x6509a, (void*)na_create_activity_stub, exp_create);
    patch_call6(base + 0x65338, (void*)na_create_activity_stub, exp_create);
    s_na_patched = true;
    ALOGI("Installed NativeActivity Houdini hook at libandroid_runtime.so+%p", (void*)base);
}

