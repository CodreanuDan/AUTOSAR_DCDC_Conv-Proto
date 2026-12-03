/*
 * Filename: EcuM.c
 * @brief: Contains state machine definitions and initialization flow for EcuM
 * @author: Codreanu Dan ( Senior Project Architect: ComplicatedAsFuckEngineeringSolutions SRL (CAFES SRL))
 */
#pragma GCC optimize ("Os")

/* Core libs */
#include <avr/interrupt.h>
#include <avr/sleep.h>

/* Project specific libs */
#include "EcuM.h"
#include "PortSf.h"
#include "DioSf.h"
#include "AdcSf.h"
#include "PwmSf.h"
#include "GptSf.h"
#include "UartSf.h"
#include "WdgSf.h"
#include "NvM.h"
#include "DemSf.h"
#include "ComSf.h"
#include "DcmSf.h"
#include "Rte.h"
#include "IoHwAb.h"
#include "I2cSf.h"
#include "Sht21Sf.h"
#include "ParamHdl.h"
#include "GwCmdSf.h"

/*******************************************************
 *            START OF VARIABLE DEFINITIONS
 *******************************************************/

/* 1 = hard reset also saves NvM; 0 = like losing KL30 (setpoint/PID mode/DTC status of this power cycle not stored).
 * Coding data is always stored when written. */
#define ECUM_HARD_RESET_SAVES_NVM   0

#define ECUM_RESET_MAGIC   0xA5U
static volatile uint8_t s_nv_reset_magic __attribute__((section(".noinit")));
static volatile uint8_t s_nv_reset_type  __attribute__((section(".noinit")));
static EcuM_ResetCauseType s_reset_cause = ECUM_RESETCAUSE_POWER_ON;

/* 1 = real hardware deployment: true MCU Power-down sleep, wakes only via
 *     the KL15 pin edge (PCINT2) or a hardware reset - cannot be woken by
 *     a diagnostic command, matching a real node with no dedicated bus-wake
 *     transceiver.
 * 0 = simulation/bench testing: "sleep" is a logical state only - the MCU
 *     keeps running, UART/DCM stay fully live and reachable, only PWM,
 *     relays, and cyclic TX are suppressed. */
#define ECUM_USE_REAL_SLEEP   0

static EcuM_StateType s_ecum_state       = ECUM_STATE_STARTUP;
static EcuM_ResetType s_ecum_reset_req   = ECUM_RESET_NONE;

static bool s_ecum_sleep_req = false;

#define ECUM_SLEEP_GRACE_MS   10000UL
static uint32_t s_ecum_linger_start_tick = 0UL;

/********************************************************
 *             START OF FUNCTION DEFINITIONS
 *******************************************************/

static void EcuM_EvaluateResetCause(void)
{
    uint8_t mcusr = MCUSR;
    MCUSR = 0U;          /* otherwise WDE stays forced after a watchdog reset */
    wdt_disable();       /* re-armed in EcuM_Init step 7 */

    if ((s_nv_reset_magic == ECUM_RESET_MAGIC) && ((mcusr == 0U) || ((mcusr & (1U << WDRF)) != 0U)))
        s_reset_cause = (s_nv_reset_type == (uint8_t)ECUM_RESET_HARD) ? ECUM_RESETCAUSE_UDS_HARD : ECUM_RESETCAUSE_UDS_KEY_OFF_ON;
    else if ((mcusr & (1U << WDRF)) != 0U)  s_reset_cause = ECUM_RESETCAUSE_WATCHDOG;
    else if ((mcusr & (1U << BORF)) != 0U)  s_reset_cause = ECUM_RESETCAUSE_BROWN_OUT;
    else if ((mcusr & (1U << EXTRF)) != 0U) s_reset_cause = ECUM_RESETCAUSE_EXTERNAL;
    else                                    s_reset_cause = ECUM_RESETCAUSE_POWER_ON;

    s_nv_reset_magic = 0U;
}

EcuM_ResetCauseType EcuM_GetResetCause(void) { return s_reset_cause; }

/**
 * Function name: EcuM_Init
 * @brief Executes startup sequence: initializes MCAL drivers, NvM, BSW, and RTE.
 * @param: void
 * @return: void
 */
void EcuM_Init(void)
{
    /* 1. Check if an active reset cause is active*/
	EcuM_EvaluateResetCause();

    /* 2. Initialize Microcontroller Ports */
    Port_Init();

	/* 3. KL15 Manager */
	Dio_Kl15_InterruptInit();
	IoHwAb_Kl15_Init();
	bool kl15_initial = (Dio_ReadChannel(DIO_CHANNEL_KL15_IN) == STD_HIGH);

    /* 4. Initialize Diagnostic Event Manager */
    Dem_Init();

    /* 5. Initialize Non-Volatile Memory & Restore Persistent Configurations */
    NvM_Init();
    NvM_ReadAll();
	ParamHdl_Init();      /* after NvM: coding defaults to RTE (RecoveryMode, FanMode) */

    /* 6. Initialize Communication and Diagnostic Modules */
	GwCmd_Init();         /* master command supervision: state cleared before the first frame can arrive */
    Uart_Init(DEFAULT_BAUD_RATE);
    Dcm_Init();

    /* 7. Initialize Hardware Timers and Drivers */
    Adc_Init();
    Timer0_TickInit();
    Timer1_Pwm_Init(Rte_Read_TargetFrequency()); /* Default initial PWM frequency: 100Hz */
	Timer2_Pwm_Init(); 							 /* Fan Control nitial PWM frequency: 244Hz */

    /* 8. Initialize Watchdog Timer (2 seconds timeout) */
    Wdg_Init(WDTO_2S);

	/* 9. Initialize I2C Peripheral (and its dependecies: SHT21)  */
	I2c_Init();
	Sht21_Init();

    /* 10. Enable Global Interrupts */
    sei();

    /* 11. Transition to RUN state */
	if (kl15_initial == true)
	{
		s_ecum_state = ECUM_STATE_RUN;
	}
	else
	{
		/* KL15 already off at cold boot - nothing was ever actively running
		 * or transmitting, so there's nothing to gracefully wind down via
		 * the TX linger (that's only meaningful coming out of RUN). Park
		 * directly and go straight to sleep. */
		Pwm_SetDutyCycle(0U, 0U);
		Pwm_Fan_SetDuty(0U);
		Dio_WriteChannel(DIO_CHANNEL_RELAY_IN, STD_LOW);
		Dio_WriteChannel(DIO_CHANNEL_RELAY_OUT, STD_LOW);
		s_ecum_state = ECUM_STATE_SLEEP;
		s_ecum_sleep_req = true;              /* primes it directly - EcuM_RequestSleep()'s RUN-only guard would otherwise block this before RUN is ever entered */

	}
}

/**
 * Function name: EcuM_MainFunction
 * @brief Central state machine scheduler running main background loops.
 * @param: void
 * @return: void
 */
void EcuM_MainFunction(void)
{

    switch (s_ecum_state)
    {
        case ECUM_STATE_STARTUP:
            /* Handled entirely within EcuM_Init() */
            break;

        case ECUM_STATE_RUN:
            /* 1. Service the Watchdog timer periodically */
			Wdg_Trigger();

            /* 2. Check if a software reset or shutdown was requested via DCM */
            if (s_ecum_reset_req != ECUM_RESET_NONE)
            {
                s_ecum_state = ECUM_STATE_SHUTDOWN;
            }
			else if (s_ecum_sleep_req == true)
			{
				s_ecum_state = ECUM_STATE_SHUTDOWN;
			}
            break;

        case ECUM_STATE_SHUTDOWN:
			/* Leaving RUN - no watchdog needed until we return */
			Wdg_Disable();  

            /* 2. Disable PWM outputs and safely set relays to LOW */
            Pwm_SetDutyCycle(0U, 0U);
            Dio_WriteChannel(DIO_CHANNEL_RELAY_IN, STD_LOW);
            Dio_WriteChannel(DIO_CHANNEL_RELAY_OUT, STD_LOW);

		#if (ECUM_HARD_RESET_SAVES_NVM == 0)
			if (s_ecum_reset_req != ECUM_RESET_HARD)
		#endif
			{
				/* 3. Save all persistent calibrations and fault memories to EEPROM via NvM */
				NvM_WriteAll();
			}

            /* 4. Perform hardware reset if requested via UDS 0x11 */
			if (s_ecum_reset_req != ECUM_RESET_NONE)
			{
				s_nv_reset_type  = (uint8_t)s_ecum_reset_req;
				s_nv_reset_magic = ECUM_RESET_MAGIC;
				Uart_FlushTx();          /* let 51 xx leave the UART */
				Wdg_PerformReset();
			}
			
			/* 5. Perform KL15 off cycle if requested via UDS KL15 Emulation or real KL15 */
			else if (s_ecum_sleep_req == true)
			{
			#if (ECUM_USE_REAL_SLEEP == 1)
				s_ecum_sleep_req = false;
			#endif
				s_ecum_state = ECUM_STATE_PRE_SLEEP;        
			}
			break;

		case ECUM_STATE_PRE_SLEEP:
			if (s_ecum_sleep_req == false)
			{
				Wdg_Init(WDTO_2S);               /* re-arm watchdog immediately on wake */
				s_ecum_state = ECUM_STATE_RUN;   /* KL15 came back during the window - cancel, resume normally */
			}
			else if ((g_tick_ms - s_ecum_linger_start_tick) >= ECUM_SLEEP_GRACE_MS)
			{
				Rte_Write_FanDuty(0U);            /* clear the stale request first */
				Pwm_Fan_SetDuty(0U);                  /* fan OFF at the end of the after-run */
				s_ecum_state = ECUM_STATE_SLEEP;
			}
			break;

        case ECUM_STATE_SLEEP:
		#if (ECUM_USE_REAL_SLEEP == 1)
			set_sleep_mode(SLEEP_MODE_PWR_DOWN);
			sleep_enable();
			sleep_cpu();        /* halts here until KL15 on PC_INT wakes it */
			sleep_disable();
			Wdg_Init(WDTO_2S);  /* re-arm watchdog immediately on wake */
			s_ecum_state = ECUM_STATE_RUN;
		#else
			/* Mock sleep: stay here, fully responsive, until EcuM_RequestWake()
			 * clears the pending-sleep flag - via the real KL15 pin or the 0x0127
			 * diagnostic override, both already call it. */
			wdt_disable();   /* don't let the watchdog fire while we're asleep */
			if (s_ecum_sleep_req == false)
			{
                Wdg_Init(WDTO_2S);   /* re-arm watchdog immediately on wake */
				s_ecum_state = ECUM_STATE_RUN;
			}
		#endif
			break;

        default:
            s_ecum_state = ECUM_STATE_RUN;
            break;
    }
}

/**
 * Function name: EcuM_SetResetRequest
 * @brief Sets the requested reset type flag (called by DcmSf for UDS 0x11).
 * @param: EcuM_ResetType reset_type
 * @return: void
 */
void EcuM_SetResetRequest(EcuM_ResetType reset_type)
{
    if (s_ecum_state == ECUM_STATE_RUN)
    {
        s_ecum_reset_req = reset_type;
    }
}

/**
 * Function name: EcuM_GetState
 * @brief Returns the current operational state of the ECU.
 * @param: void
 * @return: EcuM_StateType
 */
EcuM_StateType EcuM_GetState(void)
{
    return s_ecum_state;
}

void EcuM_RequestSleep(void)
{
    if ((s_ecum_state == ECUM_STATE_RUN) && (s_ecum_sleep_req == false))
    {
        s_ecum_sleep_req = true;
		s_ecum_linger_start_tick = g_tick_ms;
    }
}

void EcuM_RequestWake(void)
{
    s_ecum_sleep_req = false;   /* cancels a pending sleep if KL15 flickers back ON in time */
}

/************* END OF FUNCTION DEFINITIONS ************/

/* End of EcuM.c */