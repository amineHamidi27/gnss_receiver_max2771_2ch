/* minimal JNI stub for host replay of rtk_engine.c */
#ifndef JNI_STUB_H
#define JNI_STUB_H
typedef int jint; typedef double jdouble; typedef unsigned char jboolean; typedef signed char jbyte;
typedef void *jclass; typedef const char *jstring; typedef jbyte *jbyteArray; typedef double *jdoubleArray;
#define JNIEXPORT
#define JNICALL
#define JNI_ABORT 2
struct JNINativeInterface_ {
    const char *(*GetStringUTFChars)(void *, jstring, void *);
    void (*ReleaseStringUTFChars)(void *, jstring, const char *);
    jbyte *(*GetByteArrayElements)(void *, jbyteArray, void *);
    void (*ReleaseByteArrayElements)(void *, jbyteArray, jbyte *, jint);
    jdoubleArray (*NewDoubleArray)(void *, jint);
    void (*SetDoubleArrayRegion)(void *, jdoubleArray, jint, jint, const double *);
    jstring (*NewStringUTF)(void *, const char *);
};
typedef const struct JNINativeInterface_ *JNIEnv;
#endif
