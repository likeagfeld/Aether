#ifndef OM_FATAL_H
#define OM_FATAL_H
void om_fatal(const char *what, int code);
/* run once at the start of om_fatal, before its lines are written -- main.c stops the start-up
 * interstitial and prints the boot log there, whichever module the fatal error comes from. */
void om_fatal_set_hook(void (*fn)(void));
void om_exit_set_silence(void (*fn)(void));
void om_return_official(void);   /* never returns on success; a failure is named on row 27 and the screen stays */
int om_reset_console(void);      /* SMPC SYSRES; returns only on failure (the rc, also named on row 27) */
#endif
