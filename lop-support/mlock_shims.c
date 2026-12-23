/* z/OS: no mlock/munlock in LE; no-op stubs (advisory memory locking only) */
int mlock(const void *addr, unsigned long len) { (void)addr; (void)len; return 0; }
int munlock(const void *addr, unsigned long len) { (void)addr; (void)len; return 0; }
