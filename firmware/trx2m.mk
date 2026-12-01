# 2 m CW/SSB transceiver rev A firmware – STM32H743VIT6
TARGET  = trx2m_revA
BUILD   = build
CMSIS_DEV  = ext/cmsis-device-h7
CMSIS_CORE = ext/cmsis-core/CMSIS/Core

PREFIX ?= arm-none-eabi-
CC  = $(PREFIX)gcc
AS  = $(PREFIX)gcc -x assembler-with-cpp
CP  = $(PREFIX)objcopy
SZ  = $(PREFIX)size

MCU   = -mcpu=cortex-m7 -mthumb -mfpu=fpv5-d16 -mfloat-abi=hard
DEFS  = -DSTM32H743xx
INCS  = -Isrc -I$(CMSIS_DEV)/Include -I$(CMSIS_CORE)/Include
OPT  ?= -O2
CFLAGS  = $(MCU) $(DEFS) $(INCS) $(OPT) -std=gnu11 -Wall -Wextra -Wno-unused-parameter \
          -ffunction-sections -fdata-sections -fsingle-precision-constant -g3
LDFLAGS = $(MCU) -specs=nano.specs -specs=nosys.specs -Tstm32h743_flash.ld \
          -Wl,-Map=$(BUILD)/$(TARGET).map,--cref -Wl,--gc-sections -Wl,--print-memory-usage
LIBS    = -lc -lm -lnosys

SRCS = src/main.c src/hw.c src/sai_audio.c src/si5351.c src/codec.c src/dsp.c src/lcd.c src/radio.c \
       src/charger.c src/syscalls.c $(CMSIS_DEV)/Source/Templates/system_stm32h7xx.c
ASRC = $(CMSIS_DEV)/Source/Templates/gcc/startup_stm32h743xx.s

OBJS = $(addprefix $(BUILD)/,$(notdir $(SRCS:.c=.o))) $(addprefix $(BUILD)/,$(notdir $(ASRC:.s=.o)))
vpath %.c $(sort $(dir $(SRCS)))
vpath %.s $(sort $(dir $(ASRC)))

all: $(BUILD)/$(TARGET).elf $(BUILD)/$(TARGET).hex $(BUILD)/$(TARGET).bin

$(BUILD)/%.o: %.c src/*.h | $(BUILD)
	$(CC) -c $(CFLAGS) $< -o $@
$(BUILD)/%.o: %.s | $(BUILD)
	$(AS) -c $(MCU) $< -o $@
$(BUILD)/$(TARGET).elf: $(OBJS) stm32h743_flash.ld
	$(CC) $(OBJS) $(LDFLAGS) $(LIBS) -o $@
	$(SZ) $@
$(BUILD)/%.hex: $(BUILD)/%.elf
	$(CP) -O ihex $< $@
$(BUILD)/%.bin: $(BUILD)/%.elf
	$(CP) -O binary -S $< $@
$(BUILD):
	mkdir -p $@

# Flash with ST-Link (stlink-tools) or OpenOCD
flash: $(BUILD)/$(TARGET).bin
	st-flash --reset write $< 0x08000000
flash-openocd: $(BUILD)/$(TARGET).elf
	openocd -f interface/stlink.cfg -f target/stm32h7x.cfg -c "program $< verify reset exit"
dfu: $(BUILD)/$(TARGET).bin
	dfu-util -a 0 -s 0x08000000:leave -D $<

test:
	gcc -O2 -DHOST_TEST -Isrc -o $(BUILD)/test_host test/test_host.c src/dsp.c src/si5351.c -lm
	./$(BUILD)/test_host

clean:
	rm -rf $(BUILD)
.PHONY: all clean flash flash-openocd dfu test
