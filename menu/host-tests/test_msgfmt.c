/* menu/host-tests/test_msgfmt.c -- see msgfmt.h. */
#include "th.h"
#include "msgfmt.h"

/* How the line must not be built: the reason, then " rc ", then the number, each cut only at the line's end, so a
 * long reason leaves no room for the number. Only here to compare with om_msg_rc. */
static void old_buggy(char *out, uint32_t cap, const char *prefix, const char *reason, int rc)
{
    char t[12], num[12];
    unsigned u = rc < 0 ? 0u - (unsigned)rc : (unsigned)rc;
    int n = 0, i = 0;
    do { t[n++] = (char)('0' + u % 10); u /= 10; } while (u);
    if (rc < 0) num[i++] = '-';
    while (n) num[i++] = t[--n];
    num[i] = 0;
    strcpy(out, prefix);
    strncat(out, reason, cap - 1 - strlen(out));
    strncat(out, " rc ", cap - 1 - strlen(out));
    strncat(out, num, cap - 1 - strlen(out));
}

int main(void)
{
    char out[41];
    /* menu/ui/art.c's BOX.TGA prefix (13 characters) and the longest om_tga_strerror() reason (27) fill the 40
     * exactly, so nothing is left for the number */
    const char *prefix = "ART: BOX.TGA ";
    const char *reason = "TGA bit depth not supported";

    /* the old way drops the rc entirely */
    old_buggy(out, sizeof out, prefix, reason, -120);
    CHECK_INT((int)strlen(out), 40);
    CHECK(strstr(out, "-120") == NULL);                    /* the bug: the rc is gone */
    printf("test_msgfmt: old buggy formatter drops rc -120 for the worst-case reason (as expected)\n");

    /* GREEN: om_msg_rc keeps the rc fully visible by truncating only the reason. The line is
     * exactly full (13 prefix + 19 truncated reason + 8 suffix = 40), and the rc is intact. */
    om_msg_rc(out, sizeof out, prefix, reason, -120);
    CHECK_INT((int)strlen(out), 40);
    CHECK(strstr(out, " rc -120") != NULL);

    /* A 4-digit negative rc: " rc -9999" is one character longer than " rc -120", so one less of the reason survives,
     * and the line is still exactly full */
    om_msg_rc(out, sizeof out, prefix, reason, -9999);
    CHECK_INT((int)strlen(out), 40);
    CHECK(strstr(out, " rc -9999") != NULL);

    /* Short prefix + short reason: nothing is truncated, exact text survives untouched. */
    om_msg_rc(out, sizeof out, "ART: ", "ART.PAK CRC", 0);
    CHECK_STR(out, "ART: ART.PAK CRC rc 0");

    /* Zero-length reason still gets the rc appended correctly. */
    om_msg_rc(out, sizeof out, "X: ", "", -1);
    CHECK_STR(out, "X:  rc -1");

    /* folders.c's own prefix (28 characters), a long reason and the longest rc: the rc is still there */
    om_msg_rc(out, sizeof out, "LAUNCH FAILED: LAUNCHER.BIN ", "some very long error description text", -9999);
    CHECK_INT((int)strlen(out), 40);
    CHECK(strstr(out, " rc -9999") != NULL);

    /* cap boundary: cap==1 yields an empty, NUL-terminated string, no overrun. */
    out[0] = 'Z';
    om_msg_rc(out, 1, "anything", "anything", -1);
    CHECK_INT(out[0], 0);

    /* The prefix alone is longer than the line: the reason goes first, then the prefix is cut to "0", but " rc -5"
     * survives */
    om_msg_rc(out, 8, "0123456789", "reason", -5);
    CHECK_INT((int)strlen(out), 7);
    CHECK(strstr(out, " rc -5") != NULL);

    return th_done("test_msgfmt");
}
