#ifdef __cplusplus
extern "C" {
#endif
#define _UNIX03_SOURCE
#define _XOPEN_SOURCE 600
#include <sys/types.h>
#include <pwd.h>
#include <grp.h>
extern int getpwuid_r(uid_t, struct passwd *, char *, size_t, struct passwd **);
extern int getgrgid_r(gid_t, struct group *, char *, size_t, struct group **);
int _posix_getpwuid_r(uid_t uid, struct passwd *pwd, char *buf, size_t buflen, struct passwd **result) {
    return getpwuid_r(uid, pwd, buf, buflen, result);
}
int _posix_getgrgid_r(gid_t gid, struct group *grp, char *buf, size_t buflen, struct group **result) {
    return getgrgid_r(gid, grp, buf, buflen, result);
}
#ifdef __cplusplus
}
#endif
