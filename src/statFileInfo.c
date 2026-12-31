#include <jni.h>
#include <sys/stat.h>

JNIEXPORT jint JNICALL
Java_com_meizu_filemanager_utils_FileOperator_getFileTypeFromJNI(JNIEnv* env, jclass cls, jstring jpath) {
    if (!jpath) return -1;
    const char* path = (*env)->GetStringUTFChars(env, jpath, NULL);
    if (!path) return -1;
    struct stat st;
    int rc = lstat(path, &st);
    (*env)->ReleaseStringUTFChars(env, jpath, path);
    if (rc != 0) return -1;
    if (S_ISDIR(st.st_mode)) return 0;
    if (S_ISREG(st.st_mode)) return 1;
    if (S_ISLNK(st.st_mode)) {
        const char* p2 = (*env)->GetStringUTFChars(env, jpath, NULL);
        struct stat st2;
        int rc2 = p2 ? stat(p2, &st2) : -1;
        if (p2) (*env)->ReleaseStringUTFChars(env, jpath, p2);
        if (rc2 == 0 && S_ISDIR(st2.st_mode)) return 0;
        return 2;
    }
    return 3;
}

JNIEXPORT jint JNICALL
Java_com_meizu_filemanager_utils_FileOperator_isSameDevFromJNI(JNIEnv* env, jclass cls, jstring jp1, jstring jp2) {
    if (!jp1 || !jp2) return -1;
    const char* p1 = (*env)->GetStringUTFChars(env, jp1, NULL);
    const char* p2 = (*env)->GetStringUTFChars(env, jp2, NULL);
    if (!p1 || !p2) {
        if (p1) (*env)->ReleaseStringUTFChars(env, jp1, p1);
        if (p2) (*env)->ReleaseStringUTFChars(env, jp2, p2);
        return -1;
    }
    struct stat s1, s2;
    int r1 = stat(p1, &s1);
    int r2 = stat(p2, &s2);
    (*env)->ReleaseStringUTFChars(env, jp1, p1);
    (*env)->ReleaseStringUTFChars(env, jp2, p2);
    if (r1 != 0 || r2 != 0) return -1;
    return (s1.st_dev == s2.st_dev) ? 1 : 0;
}
