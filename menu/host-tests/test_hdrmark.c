/* menu/host-tests/test_hdrmark.c -- the header's wordmark by ONLINE.BIN's flags (hdrmark.h), over the flag sets
 * onnet.c flags() gives: AETHER ONLINE only on the Online screens, not in the game list while still online. */
#include "th.h"
#include "hdrmark.h"

int main(void)
{
    CHECK_INT(om_hdr_online_mark(0), 0);                                           /* offline, the library */
    CHECK_INT(om_hdr_online_mark(OM_ON_F_ON | OM_ON_F_CHIP), 0);                   /* online, back in the library */
    CHECK_INT(om_hdr_online_mark(OM_ON_F_ON | OM_ON_F_CHIP | OM_ON_F_PICK), 0);    /* New room's game picker */
    CHECK_INT(om_hdr_online_mark(OM_ON_F_SCREEN | OM_ON_F_BODY), 1);               /* the Online screens, offline */
    CHECK_INT(om_hdr_online_mark(OM_ON_F_ON | OM_ON_F_SCREEN | OM_ON_F_BODY), 1);  /* the Lobby, a room */
    CHECK_INT(om_hdr_online_mark(OM_ON_F_SCREEN | OM_ON_F_BODY | OM_ON_F_ISTL), 1);/* the connect screen */
    CHECK_INT(om_hdr_online_mark(OM_ON_F_ON | OM_ON_F_SCREEN), 1);                 /* a dialog over the library */
    return th_done("test_hdrmark");
}
