###############################################################################
# Makefile for project 
###############################################################################

## General options
PROJECT = 
MCU = Arduino Uno
COMPILER = "Arduino AVR (Proteus)"
TARGET = Debug
SHELL = C:\WINDOWS\system32\cmd.exe

## Tools general options
APPFLAGS=-C pro328 -T -std=gnu++11 -T -fno-threadsafe-statics -N atmega328p -F 16000000 -U "D:/PROTEUS_NOU/Proteus 8 Professional/DATA/VSM Studio/drivers/Arduino"
CCFLAGS=-Wall -gdwarf-2 -fno-exceptions -ffunction-sections -fdata-sections -DF_CPU=16000000 -I .. -I "D:/PROTEUS_NOU/Proteus 8 Professional/DATA/VSM Studio/drivers/Arduino" -DARDUINO_ARCH_AVR @arduino/libs.inc -std=gnu++11 -fno-threadsafe-statics -O0 -mmcu=atmega328p
LDFLAGS=-Wl,--gc-sections -lm -mmcu=atmega328p

## Processing Tools
FLOWCHART=
APP=mksketch
CC=avr-gcc
ASM=avr-gcc
LD=avr-gcc
#  C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/Debug.elf: TOOL=LD
#  Post: avr-objcopy -O ihex -R .eeprom "./Debug.elf" "./Debug.hex"
#  Post: avr-objcopy -j .eeprom --set-section-flags=.eeprom="alloc,load" --change-section-lma .eeprom=0 --no-change-warnings -O ihex "./Debug.elf" "./Debug.eep" || exit 0 
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/main.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/main.cpp: TOOL=APP
#        Post: make -f arduino/Makefile all
#           C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/main.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/AdcSf.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/AdcSf.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/ComSf.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/ComSf.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/DcmSf.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/DcmSf.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/DemSf.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/DemSf.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/DioSf.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/DioSf.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/EcuM.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/EcuM.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/GptSf.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/GptSf.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/IoHwAb.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/IoHwAb.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/NvM.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/NvM.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/PduR.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/PduR.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/PortSf.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/PortSf.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/PwmSf.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/PwmSf.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/Rte.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/Rte.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/SWC_PidController.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/SWC_PidController.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/SWC_SensorMeasurement.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/SWC_SensorMeasurement.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/UartSf.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/UartSf.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/WdgSf.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/WdgSf.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/I2cSf.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/I2cSf.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/Sht21Sf.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/Sht21Sf.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/SWC_CoolingCtrl.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/SWC_CoolingCtrl.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/SWC_SafetyMonitor.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/SWC_SafetyMonitor.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/ParamHdl.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/ParamHdl.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/SWC_RoutineCtrl.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/SWC_RoutineCtrl.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/StimSf.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/StimSf.c
#     C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/ARDUINO UNO/Debug/GwCmdSf.o: TOOL=CC
#        C:/Users/dan/AppData/Local/Temp/VSM Studio/b5e8b3dbd52e4acdb6926db3bbc4e82f/Arduino Uno/GwCmdSf.c

# Build tree:
all:	Debug

Debug:	Debug.elf
	avr-size "Debug.ELF"

Debug.elf:	main.o AdcSf.o ComSf.o DcmSf.o DemSf.o DioSf.o EcuM.o GptSf.o IoHwAb.o NvM.o PduR.o PortSf.o PwmSf.o Rte.o SWC_PidController.o SWC_SensorMeasurement.o UartSf.o WdgSf.o I2cSf.o Sht21Sf.o SWC_CoolingCtrl.o SWC_SafetyMonitor.o ParamHdl.o SWC_RoutineCtrl.o StimSf.o GwCmdSf.o 
	$(LD) $(LDFLAGS)  -o "./Debug.elf" "main.o" "AdcSf.o" "ComSf.o" "DcmSf.o" "DemSf.o" "DioSf.o" "EcuM.o" "GptSf.o" "IoHwAb.o" "NvM.o" "PduR.o" "PortSf.o" "PwmSf.o" "Rte.o" "SWC_PidController.o" "SWC_SensorMeasurement.o" "UartSf.o" "WdgSf.o" "I2cSf.o" "Sht21Sf.o" "SWC_CoolingCtrl.o" "SWC_SafetyMonitor.o" "ParamHdl.o" "SWC_RoutineCtrl.o" "StimSf.o" "GwCmdSf.o" arduino/arduino.a -lm
	avr-objcopy -O ihex -R .eeprom "./Debug.elf" "./Debug.hex"
	avr-objcopy -j .eeprom --set-section-flags=.eeprom="alloc,load" --change-section-lma .eeprom=0 --no-change-warnings -O ihex "./Debug.elf" "./Debug.eep" || exit 0 

main.o:	main.cpp 
	$(CC) $(CCFLAGS)  -o "main.o" -c "main.cpp"

main.cpp:	../main.c 
	$(APP) $(APPFLAGS)  -A "C:\Program Files (x86)\Labcenter Electronics\Proteus 8 Professional\Tools\Arduino" -O main.cpp "../main.c"
	make -f arduino/Makefile all

AdcSf.o:	../AdcSf.c 
	$(CC) $(CCFLAGS)  -o "AdcSf.o" -c "../AdcSf.c"

ComSf.o:	../ComSf.c 
	$(CC) $(CCFLAGS)  -o "ComSf.o" -c "../ComSf.c"

DcmSf.o:	../DcmSf.c 
	$(CC) $(CCFLAGS)  -o "DcmSf.o" -c "../DcmSf.c"

DemSf.o:	../DemSf.c 
	$(CC) $(CCFLAGS)  -o "DemSf.o" -c "../DemSf.c"

DioSf.o:	../DioSf.c 
	$(CC) $(CCFLAGS)  -o "DioSf.o" -c "../DioSf.c"

EcuM.o:	../EcuM.c 
	$(CC) $(CCFLAGS)  -o "EcuM.o" -c "../EcuM.c"

GptSf.o:	../GptSf.c 
	$(CC) $(CCFLAGS)  -o "GptSf.o" -c "../GptSf.c"

IoHwAb.o:	../IoHwAb.c 
	$(CC) $(CCFLAGS)  -o "IoHwAb.o" -c "../IoHwAb.c"

NvM.o:	../NvM.c 
	$(CC) $(CCFLAGS)  -o "NvM.o" -c "../NvM.c"

PduR.o:	../PduR.c 
	$(CC) $(CCFLAGS)  -o "PduR.o" -c "../PduR.c"

PortSf.o:	../PortSf.c 
	$(CC) $(CCFLAGS)  -o "PortSf.o" -c "../PortSf.c"

PwmSf.o:	../PwmSf.c 
	$(CC) $(CCFLAGS)  -o "PwmSf.o" -c "../PwmSf.c"

Rte.o:	../Rte.c 
	$(CC) $(CCFLAGS)  -o "Rte.o" -c "../Rte.c"

SWC_PidController.o:	../SWC_PidController.c 
	$(CC) $(CCFLAGS)  -o "SWC_PidController.o" -c "../SWC_PidController.c"

SWC_SensorMeasurement.o:	../SWC_SensorMeasurement.c 
	$(CC) $(CCFLAGS)  -o "SWC_SensorMeasurement.o" -c "../SWC_SensorMeasurement.c"

UartSf.o:	../UartSf.c 
	$(CC) $(CCFLAGS)  -o "UartSf.o" -c "../UartSf.c"

WdgSf.o:	../WdgSf.c 
	$(CC) $(CCFLAGS)  -o "WdgSf.o" -c "../WdgSf.c"

I2cSf.o:	../I2cSf.c 
	$(CC) $(CCFLAGS)  -o "I2cSf.o" -c "../I2cSf.c"

Sht21Sf.o:	../Sht21Sf.c 
	$(CC) $(CCFLAGS)  -o "Sht21Sf.o" -c "../Sht21Sf.c"

SWC_CoolingCtrl.o:	../SWC_CoolingCtrl.c 
	$(CC) $(CCFLAGS)  -o "SWC_CoolingCtrl.o" -c "../SWC_CoolingCtrl.c"

SWC_SafetyMonitor.o:	../SWC_SafetyMonitor.c 
	$(CC) $(CCFLAGS)  -o "SWC_SafetyMonitor.o" -c "../SWC_SafetyMonitor.c"

ParamHdl.o:	../ParamHdl.c 
	$(CC) $(CCFLAGS)  -o "ParamHdl.o" -c "../ParamHdl.c"

SWC_RoutineCtrl.o:	../SWC_RoutineCtrl.c 
	$(CC) $(CCFLAGS)  -o "SWC_RoutineCtrl.o" -c "../SWC_RoutineCtrl.c"

StimSf.o:	../StimSf.c 
	$(CC) $(CCFLAGS)  -o "StimSf.o" -c "../StimSf.c"

GwCmdSf.o:	../GwCmdSf.c 
	$(CC) $(CCFLAGS)  -o "GwCmdSf.o" -c "../GwCmdSf.c"

# bootloader - attach bootloader to the firmware
bootloader:
	avr-objcopy -O ihex -R .eeprom "./Debug.elf" "./Debug.hex"
	copy /b bootloader.hex+"./Debug.hex" "with.bootloader.hex"

# tidy - delete all temporary files which are not involved in the target generation
tidy:
	rm -rf ./main.d
	rm -rf ./AdcSf.d
	rm -rf ./ComSf.d
	rm -rf ./DcmSf.d
	rm -rf ./DemSf.d
	rm -rf ./DioSf.d
	rm -rf ./EcuM.d
	rm -rf ./GptSf.d
	rm -rf ./IoHwAb.d
	rm -rf ./NvM.d
	rm -rf ./PduR.d
	rm -rf ./PortSf.d
	rm -rf ./PwmSf.d
	rm -rf ./Rte.d
	rm -rf ./SWC_PidController.d
	rm -rf ./SWC_SensorMeasurement.d
	rm -rf ./UartSf.d
	rm -rf ./WdgSf.d
	rm -rf ./I2cSf.d
	rm -rf ./Sht21Sf.d
	rm -rf ./SWC_CoolingCtrl.d
	rm -rf ./SWC_SafetyMonitor.d
	rm -rf ./ParamHdl.d
	rm -rf ./SWC_RoutineCtrl.d
	rm -rf ./StimSf.d
	rm -rf ./GwCmdSf.d
	-make -f arduino/Makefile tidy

# cleanup - delete all generated files
clean:	tidy
	rm -rf Debug.elf
	rm -rf main.o
	rm -rf main.cpp
	rm -rf AdcSf.o
	rm -rf ComSf.o
	rm -rf DcmSf.o
	rm -rf DemSf.o
	rm -rf DioSf.o
	rm -rf EcuM.o
	rm -rf GptSf.o
	rm -rf IoHwAb.o
	rm -rf NvM.o
	rm -rf PduR.o
	rm -rf PortSf.o
	rm -rf PwmSf.o
	rm -rf Rte.o
	rm -rf SWC_PidController.o
	rm -rf SWC_SensorMeasurement.o
	rm -rf UartSf.o
	rm -rf WdgSf.o
	rm -rf I2cSf.o
	rm -rf Sht21Sf.o
	rm -rf SWC_CoolingCtrl.o
	rm -rf SWC_SafetyMonitor.o
	rm -rf ParamHdl.o
	rm -rf SWC_RoutineCtrl.o
	rm -rf StimSf.o
	rm -rf GwCmdSf.o
	-make -f arduino/Makefile clean
