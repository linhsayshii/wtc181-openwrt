/*
 * Reset-button hook for the WTC181 V2 second bootloader. Part 2: the cave.
 *
 * It sits behind the U-Boot image in the normal_boot partition (partition
 * offset 0x1d800). factory_boot loads 0x20000 bytes from partition offset
 * 0x5000 to 0xa0800000, so the cave is in RAM at CAVE (0xa0818800). That is
 * inside the link-time BSS of normal_boot, which is why the stub checks the
 * word sum before it comes here. The cave is not relocated and runs uncached.
 *
 * Entered with gp = U-Boot's GOT pointer (relocated). U-Boot functions are
 * called through GOT slots:
 *   0x3c puts            0x80 getenv          0x84 simple_strtoul
 *   0x168 setenv         0x2b0 run_command    0x2c4 lzma decompress
 *   0x2c8 flush caches
 *
 * What it does: LED red, load RECOVERY_FILE by TFTP to 0x84000000 (server
 * and own address from the environment: 192.168.1.10 and 192.168.1.1),
 * unpack the LZMA stream to 0x81000000 and jump there. That is the format of
 * an OpenWrt `relocate-kernel | lzma` image, the same one normal_boot starts
 * from the kernel partition.
 *
 * If anything fails it sets s1 to 5000 and returns. s1 is the main loop's
 * boot delay in ms, so the normal boot follows after a 5 s window in which
 * the stop string "slp" on the UART gives the U-Boot prompt.
 *
 * The delay loop of this U-Boot compares raw 32-bit CP0 Count values
 * (440 000 ticks per ms) and never ends if "now + delay" passes 2^32. Count
 * is therefore set to zero first, as U-Boot's own timer_init does, and the
 * delay stays below 9761 ms.
 */
#include "addr.h"
	.set	noreorder
	.set	noat
	.text
	.globl	_start
_start:
	addiu	$sp, $sp, -0x30
	sw	$ra, 0x2c($sp)
	sw	$s0, 0x28($sp)
	sw	$s2, 0x24($sp)
	move	$s0, $gp

	lui	$t0, 0xbe00		/* LED: GPIO 3 low, GPIO 4 high = red */
	lw	$t1, 0x600($t0)
	ori	$t1, $t1, 0x18
	sw	$t1, 0x600($t0)
	lw	$t1, 0x620($t0)
	addiu	$t2, $zero, -9
	and	$t1, $t1, $t2
	ori	$t1, $t1, 0x10
	sw	$t1, 0x620($t0)

	lui	$a0, %hi(msg_banner)
	lw	$t9, 0x3c($s0)
	jalr	$t9
	addiu	$a0, $a0, %lo(msg_banner)

	lui	$a0, %hi(s_netretry)	/* one TFTP attempt, no endless retry */
	addiu	$a0, $a0, %lo(s_netretry)
	lui	$a1, %hi(s_no)
	lw	$t9, 0x168($s0)
	jalr	$t9
	addiu	$a1, $a1, %lo(s_no)

	lui	$a0, %hi(s_tftp)
	addiu	$a0, $a0, %lo(s_tftp)
	lw	$t9, 0x2b0($s0)
	jalr	$t9
	move	$a1, $zero

	lui	$a0, %hi(s_filesize)	/* set by the network code on success */
	lw	$t9, 0x80($s0)
	jalr	$t9
	addiu	$a0, $a0, %lo(s_filesize)
	beqz	$v0, fail
	nop
	move	$a0, $v0
	move	$a1, $zero
	lw	$t9, 0x84($s0)
	jalr	$t9
	addiu	$a2, $zero, 16
	beqz	$v0, fail
	move	$s2, $v0

	lui	$a0, %hi(msg_unpack)
	lw	$t9, 0x3c($s0)
	jalr	$t9
	addiu	$a0, $a0, %lo(msg_unpack)

	sw	$zero, 0x18($sp)
	lui	$a0, 0x8100		/* destination */
	addiu	$a1, $sp, 0x18		/* unpacked length, out */
	lui	$a2, 0x8400		/* source */
	lw	$t9, 0x2c4($s0)
	jalr	$t9
	move	$a3, $s2		/* source length */
	bnez	$v0, fail
	nop

	lui	$a0, %hi(msg_go)
	lw	$t9, 0x3c($s0)
	jalr	$t9
	addiu	$a0, $a0, %lo(msg_go)

	lw	$t9, 0x2c8($s0)		/* write back and invalidate the caches */
	jalr	$t9
	nop
	lui	$t9, 0x8100
	move	$a0, $zero
	move	$a1, $zero
	move	$a2, $zero
	jr	$t9
	move	$a3, $zero

fail:
	lui	$a0, %hi(msg_fail)
	lw	$t9, 0x3c($s0)
	jalr	$t9
	addiu	$a0, $a0, %lo(msg_fail)
	mtc0	$zero, $9		/* CP0 Count = 0, see the note above */
	addiu	$s1, $zero, 5000	/* main loop's boot delay, ms */
	lw	$ra, 0x2c($sp)
	lw	$s0, 0x28($sp)
	lw	$s2, 0x24($sp)
	jr	$ra
	addiu	$sp, $sp, 0x30

msg_banner:
	.asciz	"\nReset button held: recovery mode\nTFTP " RECOVERY_FILE " from serverip\n"
s_netretry:
	.asciz	"netretry"
s_no:
	.asciz	"no"
s_tftp:
	.asciz	"tftpboot 84000000 " RECOVERY_FILE
s_filesize:
	.asciz	"filesize"
msg_unpack:
	.asciz	"Unpacking the recovery image ... "
msg_go:
	.asciz	"OK\nStarting it\n"
msg_fail:
	.asciz	"\nNo recovery image started. Type slp within 5 s for the prompt.\n"
	.balign	4
