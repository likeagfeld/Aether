/* cdfail.h - a disc read's report to the helper (helper/sbhelper.py igr_diag_line), sent raw on the modem line in a
 * lockstep launch: two igrdiag.h "IGR2" lines, eight hex digits a value.
 *   CDfscctt  HIRQ:CR1  CR2:CR3  CR4:left   a failed read: file (CDF_*), step (sb/cdread.h), command code, tries; the
 *                                           command's raw answer; sectors still to come
 *   CEfscctt  E1:E2     P1:P2    zeros:waits  after it, and alone after a good read (s = 0): the answer's CR1 and CR2
 *                                           as they read at CMOK; the last play's; commands that answered zeros at
 *                                           CMOK and not after the settle; WAIT answers
 * CR1 8xxx: WAIT, not taken. CR1-CR4 zeros: no answer. FFxx: rejected.
 * No data and no calls out: CDF_FN puts it where the caller runs (cdboot.h: .text2). */
#ifndef CDFAIL_H
#define CDFAIL_H

#ifndef CDF_FN
#define CDF_FN static
#endif
#define CDF_LAUNCH_LIB 1ul              /* launch.c: the library, the game's IP */
#define CDF_LAUNCH_IP  2ul
#define CDF_LAUNCHER   3ul              /* launcher.c: the game's first file */
#define CDF_HOOK       4ul              /* cdboot.h: HOOK.BIN */
#define CDF_LSR   (*(volatile unsigned char *)0x25895015ul)
#define CDF_THR   (*(volatile unsigned char *)0x25895001ul)
#define CDF_QUIRK (*(volatile unsigned char *)0x2582503Dul)

CDF_FN unsigned long cdf_put(unsigned long sum, unsigned long c)
{
    unsigned long t, up;
    for (t = 200000; t; t--) {
        up = CDF_LSR & 0x20;
        CDF_QUIRK = 0;
        if (up) break;
    }
    CDF_THR = (unsigned char)c;
    CDF_QUIRK = 0;
    return sum + c;
}

CDF_FN unsigned long cdf_hex(unsigned long sum, unsigned long d)
{
    d &= 15;
    return cdf_put(sum, d < 10 ? '0' + d : 'A' - 10 + d);
}

CDF_FN unsigned long cdf_value(unsigned long sum, unsigned long v)
{
    int i;
    sum = cdf_put(sum, ' ');
    for (i = 0; i < 8; i++) {
        sum = cdf_hex(sum, v >> 28);
        v <<= 4;
    }
    return sum;
}

CDF_FN void cdf_line(unsigned long a, unsigned long b, unsigned long c, unsigned long d)
{
    unsigned long s = cdf_put(0, 'I'), t;
    s = cdf_put(s, 'G');
    s = cdf_put(s, 'R');
    s = cdf_put(s, '2');
    s = cdf_value(s, a);
    s = cdf_value(s, b);
    s = cdf_value(s, c);
    s = cdf_value(s, d);
    (void)cdf_put(0, ' ');
    (void)cdf_hex(0, s >> 4);
    (void)cdf_hex(0, s);
    (void)cdf_put(0, '\r');
    (void)cdf_put(0, '\n');
    for (t = 200000; t; t--) {                   /* out of the shift register before the console leaves */
        s = CDF_LSR & 0x40;
        CDF_QUIRK = 0;
        if (s) break;
    }
}

#endif
