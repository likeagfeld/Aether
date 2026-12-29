/* menu/host-tests/stub/sgl.h -- the one SGL call popup.c makes, for test_popup (host): the cache purge is a no-op on a
 * host whose two LWRAM aliases are one memory. BSD-3-Clause. */
#ifndef OM_STUB_SGL_H
#define OM_STUB_SGL_H
static inline void slCashPurge(void) {}
/* port 2 out of SGL's pad reading and back (onport2.c, test_onport2) */
#define OK 0
int slSetPortMode2(unsigned char mode);
int host_get_status(void);
#define slGetStatus() host_get_status()
#endif
