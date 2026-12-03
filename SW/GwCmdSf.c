/*
 * Filename: GwCmdSf.c
 * @brief: Master (gateway) command frame 0xC0, see GwCmdSf.h
 * @author: Codreanu Dan ( Senior Project Architect: ComplicatedAsFuckEngineeringSolutions SRL (CAFES SRL))
 */
#pragma GCC optimize ("Os")

#include "GwCmdSf.h"

#if GWCMD_ENABLED

#include "Rte.h"
#include "IoHwAb.h"
#include "DcmSf.h"
#include "EcuM.h"

/*******************************************************
 *            START OF VARIABLE DEFINITIONS
 *******************************************************/
static uint8_t  s_armed;          /* 1 after the first valid frame: timeout supervision is active */
static uint8_t  s_age;            /* 100 ms ticks since the last valid frame (saturates at the timeout) */
static uint8_t  s_hold_alive;     /* remaining ticks of the alive error flag */
static uint8_t  s_hold_chk;       /* remaining ticks of the checksum error flag */

static uint8_t  s_have_alive;     /* 1 when s_last_alive holds a valid reference */
static uint8_t  s_last_alive;

static uint8_t  s_have_prev;      /* 1 after the first frame was APPLIED: s_prev_* hold the last applied master values */
static uint16_t s_prev_setpoint;
static uint8_t  s_prev_relay;
static uint8_t  s_prev_fan_mode;
static uint8_t  s_prev_fan_duty;

/********************************************************
 *             START OF FUNCTION DEFINITIONS
 ********************************************************/

/* Forget everything: no supervision, the next valid frame applies all signals again */
static void GwCmd_Reset(void)
{
    s_armed      = 0U;
    s_age        = 0U;
    s_hold_alive = 0U;
    s_hold_chk   = 0U;
    s_have_alive = 0U;
    s_last_alive = 0U;
    s_have_prev  = 0U;
}

void GwCmd_Init(void)
{
    GwCmd_Reset();
}

/* Applies every signal that differs from the last applied master value (all signals on the first frame) */
static void GwCmd_Apply(const uint8_t *pdu)
{
    uint16_t setpoint = (uint16_t)(((uint16_t)pdu[GWCMD_IDX_SETPOINT_H] << 8U) | pdu[GWCMD_IDX_SETPOINT_L]);
    uint8_t  relay    = (uint8_t)(pdu[GWCMD_IDX_RELAY] & (GWCMD_RELAY_IN_BIT | GWCMD_RELAY_OUT_BIT));
    uint8_t  fan_mode = (pdu[GWCMD_IDX_FAN_MODE] != 0U) ? 1U : 0U;
    uint8_t  fan_duty = (pdu[GWCMD_IDX_FAN_DUTY] > 100U) ? 100U : pdu[GWCMD_IDX_FAN_DUTY];
    uint8_t  changed  = (uint8_t)(relay ^ s_prev_relay);     /* only meaningful when s_have_prev */

    if ((s_have_prev == 0U) || (setpoint != s_prev_setpoint))
    {
        Rte_Write_PidTargetSetpoint(setpoint);
    }
    if ((s_have_prev == 0U) || ((changed & GWCMD_RELAY_IN_BIT) != 0U))
    {
        IoHwAb_SetRelayInput((relay & GWCMD_RELAY_IN_BIT) != 0U ? 1U : 0U);
    }
    if ((s_have_prev == 0U) || ((changed & GWCMD_RELAY_OUT_BIT) != 0U))
    {
        IoHwAb_SetRelayOutput((relay & GWCMD_RELAY_OUT_BIT) != 0U ? 1U : 0U);
    }
    if ((s_have_prev == 0U) || (fan_mode != s_prev_fan_mode))
    {
        Rte_Write_FanMode(fan_mode);
    }
    /* the duty is stored in any mode (the cooling control uses it in manual mode only), so it is not lost
       when the master sends the duty together with, or before, the switch to manual */
    if ((s_have_prev == 0U) || (fan_duty != s_prev_fan_duty))
    {
        Rte_Write_FanManualDuty(fan_duty);
    }

    s_prev_setpoint = setpoint;
    s_prev_relay    = relay;
    s_prev_fan_mode = fan_mode;
    s_prev_fan_duty = fan_duty;
    s_have_prev     = 1U;
}

void GwCmd_RxIndication(const uint8_t *pdu_ptr)
{
    uint8_t alive;

    if ((pdu_ptr == 0) || (EcuM_GetState() == ECUM_STATE_SLEEP))
    {
        return;
    }

    /* 1. alive counter: first frame is the reference, afterwards it must be previous + 1 (mod 16) */
    alive = (uint8_t)(pdu_ptr[GWCMD_IDX_ALIVE] & GWCMD_ALIVE_MASK);
    if ((s_have_alive != 0U) && (alive != (uint8_t)((s_last_alive + 1U) & GWCMD_ALIVE_MASK)))
    {
        s_hold_alive = GWCMD_ERR_HOLD_TICKS;
        s_last_alive = alive;                 /* resync: only the broken frame is lost, not the ones after it */
        return;                               /* rejected: not applied, does not feed the timeout */
    }
    s_last_alive = alive;
    s_have_alive = 1U;

    /* 2. valid frame: feeds the timeout and arms the supervision */
    s_age   = 0U;
    s_armed = 1U;

    /* 3. tester wins: in the extended session the frame is checked but not applied.
          s_prev_* stay untouched, so a master change that was blocked is applied after 10 01 / reset. */
    if (Dcm_GetSesCtrlType() == DCM_EXTENDED_SESSION)
    {
        return;
    }

    GwCmd_Apply(pdu_ptr);
}

void GwCmd_ChecksumError(void)
{
    if (EcuM_GetState() != ECUM_STATE_SLEEP)
    {
        s_hold_chk = GWCMD_ERR_HOLD_TICKS;
    }
}

/* 100 ms */
void GwCmd_MainFunction(void)
{
    /* the ECU sleeps: no master supervision, and after the wake-up the master has to start again */
    if (EcuM_GetState() == ECUM_STATE_SLEEP)
    {
        GwCmd_Reset();
        return;
    }

    if ((s_armed != 0U) && (s_age < GWCMD_TIMEOUT_TICKS))
    {
        s_age++;
    }
    if (s_hold_alive > 0U) { s_hold_alive--; }
    if (s_hold_chk   > 0U) { s_hold_chk--; }
}

uint8_t GwCmd_GetFaultFlags(void)
{
    uint8_t flags = 0U;

    if ((s_armed != 0U) && (s_age >= GWCMD_TIMEOUT_TICKS)) { flags |= GWCMD_FLT_TIMEOUT; }
    if (s_hold_alive > 0U)                                 { flags |= GWCMD_FLT_ALIVE; }
    if (s_hold_chk   > 0U)                                 { flags |= GWCMD_FLT_CHECKSUM; }
    return flags;
}

#endif  /* GWCMD_ENABLED */

/* End of GwCmdSf.c */
