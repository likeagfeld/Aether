/* build/launcher.bin in the switchboard image; launch.c copies it to 0x00200000. */
    .section .rodata.launcher,"a"
    .align 2
    .global _launcher_image
    .global _launcher_image_end
_launcher_image:
    .incbin "build/launcher.bin"
    .align 2
_launcher_image_end:
