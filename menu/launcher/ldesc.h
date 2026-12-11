/* menu/launcher/ldesc.h -- the launch descriptors. BSD-3-Clause. */
#ifndef OM_LDESC_H
#define OM_LDESC_H
#include "handoff.h"

/* Returns image2desc's result for the disc that is emulated (0 = written), or the s_chdir error of the
 * fallback; name gets the file to emulate and dir the folder it is in (absolute, the working folder on return). */
int om_ldesc_write(const om_handoff *h, char name[12], char dir[256], int *alone);
#endif
