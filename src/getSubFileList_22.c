#include <jni.h>
#include <dirent.h>
#include <sys/stat.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <stdio.h>

typedef struct {
    char name[256];
    int is_dir;
    jlong size;
    jlong mtime;
} Entry;

static int cmp_entries(const void* a, const void* b) {
    const Entry* ea = (const Entry*)a;
    const Entry* eb = (const Entry*)b;
    if (ea->is_dir != eb->is_dir) return eb->is_dir - ea->is_dir;
    return strcasecmp(ea->name, eb->name);
}

JNIEXPORT jlong JNICALL
Java_com_meizu_filemanager_utils_FileUtils_getFileLengthFromJNI(JNIEnv* env, jclass cls, jstring jpath) {
    if (!jpath) return 0;
    const char* path = (*env)->GetStringUTFChars(env, jpath, NULL);
    if (!path) return 0;
    struct stat st;
    jlong sz = 0;
    if (stat(path, &st) == 0) sz = (jlong)st.st_size;
    (*env)->ReleaseStringUTFChars(env, jpath, path);
    return sz;
}

static int ends_with_ci(const char* name, const char* ext) {
    size_t nl = strlen(name), el = strlen(ext);
    if (nl < el) return 0;
    return strcasecmp(name + nl - el, ext) == 0;
}

JNIEXPORT jobject JNICALL
Java_com_meizu_filemanager_utils_FileUtils_getSubFileListFromJNI(
    JNIEnv* env, jclass cls, jstring jparent, jobjectArray jfilter, jint sortLan, jint sortType) {
    jclass alCls = (*env)->FindClass(env, "java/util/ArrayList");
    jmethodID alInit = (*env)->GetMethodID(env, alCls, "<init>", "()V");
    jmethodID alAdd = (*env)->GetMethodID(env, alCls, "add", "(Ljava/lang/Object;)Z");
    jobject listObj = (*env)->NewObject(env, alCls, alInit);
    if (!jparent || !listObj) return listObj;

    const char* parent = (*env)->GetStringUTFChars(env, jparent, NULL);
    if (!parent) return listObj;
    DIR* dir = opendir(parent);
    if (!dir) {
        (*env)->ReleaseStringUTFChars(env, jparent, parent);
        return listObj;
    }

    int nfilter = jfilter ? (*env)->GetArrayLength(env, jfilter) : 0;
    char** filters = NULL;
    if (nfilter > 0) {
        filters = (char**)calloc((size_t)nfilter, sizeof(char*));
        for (int i = 0; i < nfilter; i++) {
            jstring s = (jstring)(*env)->GetObjectArrayElement(env, jfilter, i);
            if (s) {
                const char* utf = (*env)->GetStringUTFChars(env, s, NULL);
                if (utf) {
                    filters[i] = strdup(utf);
                    (*env)->ReleaseStringUTFChars(env, s, utf);
                }
                (*env)->DeleteLocalRef(env, s);
            }
        }
    }

    size_t cap = 64, n = 0;
    Entry* arr = (Entry*)malloc(cap * sizeof(Entry));
    struct dirent* de;
    char full[1024];
    while ((de = readdir(dir)) != NULL) {
        if (strcmp(de->d_name, ".") == 0 || strcmp(de->d_name, "..") == 0) continue;
        snprintf(full, sizeof(full), "%s/%s", parent, de->d_name);
        struct stat st;
        if (stat(full, &st) != 0) continue;
        int is_dir = S_ISDIR(st.st_mode) ? 1 : 0;
        if (!is_dir && nfilter > 0) {
            int ok = 0;
            for (int i = 0; i < nfilter; i++) {
                if (filters[i] && ends_with_ci(de->d_name, filters[i])) { ok = 1; break; }
            }
            if (!ok) continue;
        }
        if (n == cap) {
            cap *= 2;
            arr = (Entry*)realloc(arr, cap * sizeof(Entry));
        }
        strncpy(arr[n].name, de->d_name, sizeof(arr[n].name) - 1);
        arr[n].name[sizeof(arr[n].name) - 1] = 0;
        arr[n].is_dir = is_dir;
        arr[n].size = (jlong)st.st_size;
        arr[n].mtime = (jlong)st.st_mtime * 1000LL;
        n++;
    }
    closedir(dir);
    (*env)->ReleaseStringUTFChars(env, jparent, parent);
    if (filters) {
        for (int i = 0; i < nfilter; i++) free(filters[i]);
        free(filters);
    }

    if (n > 1) qsort(arr, n, sizeof(Entry), cmp_entries);

    jclass fiCls = (*env)->FindClass(env, "com/meizu/filemanager/FileItem");
    jmethodID fiInit = (*env)->GetMethodID(env, fiCls, "<init>", "()V");
    jfieldID fName = (*env)->GetFieldID(env, fiCls, "mFileName", "Ljava/lang/String;");
    jfieldID fDir = (*env)->GetFieldID(env, fiCls, "mIsDir", "Z");
    jfieldID fSel = (*env)->GetFieldID(env, fiCls, "mIsSelected", "Z");
    jfieldID fLen = (*env)->GetFieldID(env, fiCls, "mFileLength", "J");
    jfieldID fTime = (*env)->GetFieldID(env, fiCls, "mTime", "J");

    for (size_t i = 0; i < n; i++) {
        jobject it = (*env)->NewObject(env, fiCls, fiInit);
        if (!it) break;
        jstring nm = (*env)->NewStringUTF(env, arr[i].name);
        (*env)->SetObjectField(env, it, fName, nm);
        (*env)->SetBooleanField(env, it, fDir, arr[i].is_dir ? JNI_TRUE : JNI_FALSE);
        (*env)->SetBooleanField(env, it, fSel, JNI_FALSE);
        (*env)->SetLongField(env, it, fLen, arr[i].size);
        (*env)->SetLongField(env, it, fTime, arr[i].mtime);
        (*env)->CallBooleanMethod(env, listObj, alAdd, it);
        (*env)->DeleteLocalRef(env, nm);
        (*env)->DeleteLocalRef(env, it);
    }
    free(arr);
    return listObj;
}
