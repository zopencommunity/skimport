/* Shims for symbols the IBM libc z/OS fork references with AIX/glibc names:
 *   nrecvfrom/nrecvmsg/nsendmsg -> z/OS LE recvfrom/recvmsg/sendmsg
 *   errno_location              -> LE __errno
 */
#define _ALL_SOURCE
#define _XOPEN_SOURCE_EXTENDED 1
#include <sys/socket.h>
#include <sys/types.h>
#include <errno.h>

extern int *__errno(void);

int *errno_location(void) { return __errno(); }

ssize_t nrecvfrom(int s, void *buf, size_t len, int flags,
                  struct sockaddr *addr, socklen_t *alen) {
    return recvfrom(s, buf, len, flags, addr, alen);
}

ssize_t nrecvmsg(int s, struct msghdr *msg, int flags) {
    return recvmsg(s, msg, flags);
}

ssize_t nsendmsg(int s, const struct msghdr *msg, int flags) {
    return sendmsg(s, (struct msghdr *)msg, flags);
}
