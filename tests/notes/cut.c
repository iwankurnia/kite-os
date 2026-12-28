/* Ends everything at the n-th time that a program changes a file: LD_PRELOAD for Notes, git and what git starts (test_cuts.py).
 * CUT_FILE holds two numbers, how often it has happened and when it ends; CUT_TOP is the process that goes with it.
 * A write is cut in its middle, anything else just before it happens. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <fcntl.h>
#include <signal.h>
#include <stdarg.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

static volatile int *count;

__attribute__((constructor)) static void begin(void) {
    int (*real)(const char *, int, ...) = dlsym(RTLD_NEXT, "open");
    const char *path = getenv("CUT_FILE");
    int fd = path ? real(path, O_RDWR) : -1;
    if (fd < 0) return;
    count = mmap(0, 8, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    if (count == MAP_FAILED) count = 0;
    close(fd);
}

static int now(void) { return count && __sync_add_and_fetch(&count[0], 1) >= count[1] && count[1] > 0; }

static void end(void) {
    const char *top = getenv("CUT_TOP");
    if (top) kill(atoi(top), SIGKILL);
    kill(0, SIGKILL);
    _exit(137);
}

#define REAL(name) __typeof__(&name) real = dlsym(RTLD_NEXT, #name)
#define STEP(kind, name, args, call) kind name args { REAL(name); if (now()) end(); return real call; }
STEP(int, rename, (const char *a, const char *b), (a, b))
STEP(int, renameat, (int d, const char *a, int e, const char *b), (d, a, e, b))
STEP(int, link, (const char *a, const char *b), (a, b))
STEP(int, unlink, (const char *a), (a))
STEP(int, unlinkat, (int d, const char *a, int f), (d, a, f))
STEP(int, mkdir, (const char *a, mode_t m), (a, m))
STEP(int, rmdir, (const char *a), (a))

/* What is on the disk itself, by its number, for the empty battery: CUT_LOG. */
int fsync(int fd) {
    REAL(fsync);
    if (now()) end();
    int done = real(fd);
    int (*open_)(const char *, int, ...) = dlsym(RTLD_NEXT, "open");
    ssize_t (*write_)(int, const void *, size_t) = dlsym(RTLD_NEXT, "write");
    const char *path = getenv("CUT_LOG");
    int log = path ? open_(path, O_WRONLY | O_APPEND) : -1;
    struct stat st;
    if (log >= 0) {
        if (fstat(fd, &st) == 0) { unsigned long number = st.st_ino; write_(log, &number, sizeof number); }
        close(log);
    }
    return done;
}

#define OPEN(name) int name(const char *path, int flags, ...) { REAL(name); va_list v; va_start(v, flags); \
    mode_t mode = flags & O_CREAT ? va_arg(v, mode_t) : 0; va_end(v); if ((flags & O_CREAT) && now()) end(); return real(path, flags, mode); }
OPEN(open)
OPEN(open64)
#define OPENAT(name) int name(int dir, const char *path, int flags, ...) { REAL(name); va_list v; va_start(v, flags); \
    mode_t mode = flags & O_CREAT ? va_arg(v, mode_t) : 0; va_end(v); if ((flags & O_CREAT) && now()) end(); return real(dir, path, flags, mode); }
OPENAT(openat)
OPENAT(openat64)

ssize_t write(int fd, const void *data, size_t size) {
    REAL(write);
    struct stat st;
    if (count && fstat(fd, &st) == 0 && S_ISREG(st.st_mode) && now()) { real(fd, data, size / 2); end(); }
    return real(fd, data, size);
}
