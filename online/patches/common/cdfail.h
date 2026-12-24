/* cdfail.h - a disc read stage's report to the helper (helper/sbhelper.py igr_diag_line), sent raw on the modem line in a
 * lockstep launch: igrdiag.h "IGR2" lines, all after the stage's last CD command, eight hex digits a value.
 * f: the stage (CDF_*). s: the step of its last failed try after the first (0: none; sb/cdread.h). cc: the stage's last
 * command. tt: the last read's tries. In CD, s, cc and tt are the failed try's own.
 *   CAfscctt  HIRQ:CR1  CR2:CR3  CR4:HIRQ     before the stage's first command (CR1 2xxx: the periodic report, the drive
 *                                           as it is; else an answer left unread); HIRQ after the selector commands
 *   CBfscctt  CR1:CR3   CR4:CR1  CR3:CR4      the answers to the abort (0x7500) and to the selector reset (0x48FC)
 *   CCfscctt  CR1:CR2   CR3:CR4  fields       the play's answer (the failed read's, or the last); longest sector wait
 *   CDfscctt  HIRQ:CR1  CR2:CR3  CR4:left     a failed try: the first, then the last; the command's raw answer; sectors
 *                                           still to come
 *   CEfscctt  E1:E2     CR1:CR2  zeros:waits  the last command's answer at CMOK and after the settle; commands that
 *                                           answered zeros at CMOK only; WAIT answers
 * CR1's high byte is the status (0 busy, 1 pause, 2 standby, 3 play, 4 seek, 6 open, 7 no disc; 80 WAIT, 40 data
 * transfer, 20 periodic), CR3's low byte and CR4 the FAD.
 * CDF_HOST: a host test's own cdf_line. No data and no calls out: CDF_FN puts it where the caller runs (cdboot.h: .text2). */
#ifndef CDFAIL_H
#define CDFAIL_H

#ifndef CDF_FN
#define CDF_FN static
#endif
#define CDF_LAUNCH_LIB 1ul              /* launch.c: the library, the game's IP */
#define CDF_LAUNCH_IP  2ul
#define CDF_LAUNCHER   3ul              /* launcher.c: the game's first file */
#define CDF_HOOK       4ul              /* cdboot.h: HOOK.BIN */
#define CDF_LOADER     5ul              /* loader.c, sent by launch.c */
#define CDF_SATBOOT    6ul              /* the switchboard's own Satiator boot of this disc (satboot.c), sent by launch.c */
#define CDF_LSR   (*(volatile unsigned char *)0x25895015ul)
#define CDF_THR   (*(volatile unsigned char *)0x25895001ul)
#define CDF_QUIRK (*(volatile unsigned char *)0x2582503Dul)

/* The modem as an adapter on controller port 2 (p2link.h): this code runs where no link code is, so no report goes. */
#if defined(LS_P2LINK) || defined(SB_P2LINK)
#define CDF_NO_UART
#endif

#ifndef CDF_HOST
CDF_FN unsigned long cdf_put(unsigned long sum, unsigned long c)
{
#ifndef CDF_NO_UART
    unsigned long t, up;
    for (t = 200000; t; t--) {
        up = CDF_LSR & 0x20;
        CDF_QUIRK = 0;
        if (up) break;
    }
    CDF_THR = (unsigned char)c;
    CDF_QUIRK = 0;
#endif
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
#ifdef CDF_NO_UART
    (void)t;
#else
    for (t = 200000; t; t--) {                   /* out of the shift register before the console leaves */
        s = CDF_LSR & 0x40;
        CDF_QUIRK = 0;
        if (s) break;
    }
#endif
}
#endif

#endif
