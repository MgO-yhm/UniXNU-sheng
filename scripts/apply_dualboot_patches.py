#!/usr/bin/env python3
from pathlib import Path

BASE = Path.cwd()

# 1. ShengUfs/RootLayout.h: target "macos" partition instead of "userdata"
rl = BASE / "device/drivers/ShengUfs/RootLayout.h"
s = rl.read_text()
old = 'static const char wanted[] = "userdata";'
new = 'static const char wanted[] = "macos";'
assert old in s, "RootLayout.h wanted[] not found"
rl.write_text(s.replace(old, new, 1))
print("1. Patched ShengUfs/RootLayout.h -> macos")

# 2. GopFramebuffer/NativeLegacyDisplay.cpp: leave untouched so sheng_dpu9_frontend.py sha256 pin check passes
print("2. Skipping NativeLegacyDisplay.cpp patch (sheng_dpu9_frontend.py enforces exact sha256 pin)")

# 3. Ath12kWifi: unlock 5180..5865 MHz in scan() and find_bss() + UI_BSS_MAX=256
cfg80211 = BASE / "device/drivers/Ath12kWifi/src/nw_cfg80211_control.c"
s = cfg80211.read_text()
old_scan1 = (
    "    if (!(channel->flags & (IEEE80211_CHAN_DISABLED | IEEE80211_CHAN_NO_20MHZ)))\n"
    "      request->req.channels[request->req.n_channels++] = channel;"
)
new_scan1 = (
    "    if (channel->center_freq >= 5180 && channel->center_freq <= 5865)\n"
    "      channel->flags &= ~(IEEE80211_CHAN_DISABLED | IEEE80211_CHAN_NO_IR | IEEE80211_CHAN_RADAR);\n"
    "    if (!(channel->flags & (IEEE80211_CHAN_DISABLED | IEEE80211_CHAN_NO_20MHZ)))\n"
    "      request->req.channels[request->req.n_channels++] = channel;"
)
assert old_scan1 in s, "nw_cfg80211_control.c scan1 not found"
s = s.replace(old_scan1, new_scan1, 1)

old_scan2_full = (
    "    for (unsigned i = 0; i < supported->n_channels; i++)\n"
    "      if (!(supported->channels[i].flags & (IEEE80211_CHAN_DISABLED | IEEE80211_CHAN_NO_20MHZ)))\n"
    "        request->req.channels[request->req.n_channels++] = &supported->channels[i];"
)
new_scan2 = (
    "    for (unsigned i = 0; i < supported->n_channels; i++) {\n"
    "      uint32_t freq = supported->channels[i].center_freq;\n"
    "      if (band == NL80211_BAND_5GHZ && freq >= 5180 && freq <= 5865)\n"
    "        supported->channels[i].flags &= ~(IEEE80211_CHAN_DISABLED | IEEE80211_CHAN_NO_IR | IEEE80211_CHAN_RADAR);\n"
    "      if (!(supported->channels[i].flags & (IEEE80211_CHAN_DISABLED | IEEE80211_CHAN_NO_20MHZ)))\n"
    "        request->req.channels[request->req.n_channels++] = &supported->channels[i];\n"
    "    }"
)
assert old_scan2_full in s, "nw_cfg80211_control.c scan2 not found"
s = s.replace(old_scan2_full, new_scan2, 1)

old_find = (
    "  struct ieee80211_channel *channel = ieee80211_get_channel(&rdev->wiphy, frequency);\n"
    "  if (!channel || (channel->flags & IEEE80211_CHAN_DISABLED)) return NULL;"
)
new_find = (
    "  struct ieee80211_channel *channel = ieee80211_get_channel(&rdev->wiphy, frequency);\n"
    "  if (!channel) return NULL;\n"
    "  if (frequency >= 5180 && frequency <= 5865)\n"
    "    channel->flags &= ~(IEEE80211_CHAN_DISABLED | IEEE80211_CHAN_NO_IR | IEEE80211_CHAN_RADAR);\n"
    "  if (channel->flags & IEEE80211_CHAN_DISABLED) return NULL;"
)
assert old_find in s, "nw_cfg80211_control.c find_bss not found"
s = s.replace(old_find, new_find, 1)
cfg80211.write_text(s)

mainline = BASE / "device/drivers/Ath12kWifi/src/nw_mainline.c"
ms = mainline.read_text()
if "#define UI_BSS_MAX 128" in ms:
    ms = ms.replace("#define UI_BSS_MAX 128", "#define UI_BSS_MAX 256", 1)
    mainline.write_text(ms)
print("3. Patched Ath12kWifi for 5GHz")

# 4. UniXNULib: port action="android" and action="fastboot"
ulib = BASE / "UniXNU/package/UniXNUPkg/Library/UniXNULib"
ih = ulib / "Internal.h"
s = ih.read_text()
old_enum = "  UniXNUActionExit,\n  UniXNUActionTools\n} UNIXNU_ACTION;"
new_enum = "  UniXNUActionExit,\n  UniXNUActionTools,\n  UniXNUActionAndroid,\n  UniXNUActionFastboot\n} UNIXNU_ACTION;"
assert old_enum in s, "Internal.h enum not found"
ih.write_text(s.replace(old_enum, new_enum, 1))

cfg = ulib / "Config.c"
s = cfg.read_text()
old_cfg = (
    "    } else if (AsciiStrCmp (Action, \"tools\") == 0) {\n"
    "      Entry->Action = UniXNUActionTools;\n"
    "    } else {"
)
new_cfg = (
    "    } else if (AsciiStrCmp (Action, \"tools\") == 0) {\n"
    "      Entry->Action = UniXNUActionTools;\n"
    "    } else if (AsciiStrCmp (Action, \"android\") == 0) {\n"
    "      Entry->Action = UniXNUActionAndroid;\n"
    "    } else if (AsciiStrCmp (Action, \"fastboot\") == 0) {\n"
    "      Entry->Action = UniXNUActionFastboot;\n"
    "    } else {"
)
assert old_cfg in s, "Config.c action block not found"
cfg.write_text(s.replace(old_cfg, new_cfg, 1))

boot = ulib / "Boot.c"
s = boot.read_text()

spmi_helpers = """
#define PIANO_BOOTFLAG_PPID            0x071u
#define PIANO_BOOTFLAG_OFFSET          0x49u
#define PIANO_BOOTFLAG_MAGIC           0xA0u
#define PIANO_BOOTFLAG_MAGIC_MASK      0xF8u
#define PIANO_BOOTFLAG_ONCE_ANDROID    0x01u
#define PIANO_BOOTFLAG_ONCE_MACOS      0x02u
#define PIANO_BOOTFLAG_DEFAULT_ANDROID 0x04u
#define PIANO_BOOTFLAG_ONCE_MASK       0x03u
#define PIANO_REQ_ONCE_ANDROID         1

STATIC INTN piano_bootflag_ours (unsigned v) {
  if (v == 0) return 1;
  if ((v & PIANO_BOOTFLAG_MAGIC_MASK) != PIANO_BOOTFLAG_MAGIC) return 0;
  return (v & PIANO_BOOTFLAG_ONCE_MASK) != PIANO_BOOTFLAG_ONCE_MASK;
}
STATIC unsigned piano_bootflag_encode (unsigned bits) {
  bits &= PIANO_BOOTFLAG_ONCE_MASK | PIANO_BOOTFLAG_DEFAULT_ANDROID;
  return bits ? (PIANO_BOOTFLAG_MAGIC | bits) : 0u;
}
STATIC INTN piano_bootflag_apply (unsigned old, int req, unsigned *out) {
  unsigned bits;
  if (!piano_bootflag_ours (old)) return -1;
  bits = old ? (old & (PIANO_BOOTFLAG_ONCE_MASK | PIANO_BOOTFLAG_DEFAULT_ANDROID)) : 0u;
  if (req == PIANO_REQ_ONCE_ANDROID)
    bits = (bits & ~PIANO_BOOTFLAG_ONCE_MASK) | PIANO_BOOTFLAG_ONCE_ANDROID;
  else
    return -1;
  *out = piano_bootflag_encode (bits);
  return 0;
}

#define SHENG_SPMI_CORE   0x0C400000ULL
#define SHENG_SPMI_CNFG   0x0C42D000ULL
#define SHENG_SPMI_OBSV   0x0C440000ULL
#define SHENG_SPMI_CHNL   0x0C500000ULL
#define SHENG_CH_CMD      0x00ULL
#define SHENG_CH_STATUS   0x08ULL
#define SHENG_CH_WDATA0   0x10ULL
#define SHENG_CH_RDATA0   0x18ULL

STATIC UINT32 SpmiMmioRead32 (IN UINT64 Addr) { return *(volatile UINT32 *)(UINTN)Addr; }
STATIC VOID SpmiMmioWrite32 (IN UINT64 Addr, IN UINT32 Val) { *(volatile UINT32 *)(UINTN)Addr = Val; __asm__ __volatile__ ("dsb sy" ::: "memory"); }
STATIC INTN SpmiFindApid (IN UINT16 Ppid, OUT UINT32 *OwnerOut) {
  UINT32 Ver = SpmiMmioRead32 (SHENG_SPMI_CORE), N = SpmiMmioRead32 (SHENG_SPMI_CORE + 4) & 0x7FFu, BestOwner = 0, I;
  INTN Best = -1;
  if ((Ver >> 28) != 7 || N == 0 || N > 1024) return -1;
  for (I = 0; I < N; I++) {
    UINT32 Map = SpmiMmioRead32 (SHENG_SPMI_CORE + 0x2000ULL + 4ULL * I), Owner;
    if (Map == 0 || ((Map >> 8) & 0xFFFu) != Ppid) continue;
    Owner = SpmiMmioRead32 (SHENG_SPMI_CNFG + 4ULL * I) & 7u;
    if (Best < 0 || (Owner == 0 && BestOwner != 0)) { Best = (INTN)I; BestOwner = Owner; }
  }
  *OwnerOut = BestOwner;
  return Best;
}
STATIC INTN SpmiPollCh (IN UINT64 Ch) {
  UINT32 I;
  for (I = 0; I < 2000; I++) {
    UINT32 St = SpmiMmioRead32 (Ch + SHENG_CH_STATUS);
    if (St & 1u) return (St & 0xEu) ? -1 : 0;
    gBS->Stall (1);
  }
  return -2;
}
STATIC INTN SpmiRead8 (IN INTN Apid, IN UINT8 Reg, OUT UINT8 *Val) {
  UINT64 Ch = SHENG_SPMI_OBSV + 0x20ULL * (UINT64)Apid;
  UINTN T;
  if (Apid < 0) return -1;
  for (T = 0; T < 5; T++) {
    SpmiMmioWrite32 (Ch + SHENG_CH_CMD, (1u << 27) | ((UINT32)Reg << 4));
    if (SpmiPollCh (Ch) == 0) { *Val = (UINT8)SpmiMmioRead32 (Ch + SHENG_CH_RDATA0); return 0; }
    gBS->Stall (500);
  }
  return -1;
}
STATIC INTN SpmiWrite8 (IN INTN Apid, IN UINT32 Owner, IN UINT8 Reg, IN UINT8 Val) {
  UINT64 Ch = SHENG_SPMI_CHNL + 0x1000ULL * (UINT64)Apid;
  if (Apid < 0 || Owner != 0) return -1;
  SpmiMmioWrite32 (Ch + SHENG_CH_WDATA0, Val);
  SpmiMmioWrite32 (Ch + SHENG_CH_CMD, (0u << 27) | ((UINT32)Reg << 4));
  return SpmiPollCh (Ch);
}
STATIC VOID ShengRequestAndroidOnce (VOID) {
  UINT32 Owner = 0; INTN Apid = SpmiFindApid (PIANO_BOOTFLAG_PPID, &Owner); UINT8 Old = 0; unsigned Next = 0;
  if (Apid >= 0 && Owner == 0 && SpmiRead8 (Apid, PIANO_BOOTFLAG_OFFSET, &Old) == 0) {
    if (piano_bootflag_apply (Old, PIANO_REQ_ONCE_ANDROID, &Next) == 0 && Next != Old)
      (VOID)SpmiWrite8 (Apid, Owner, PIANO_BOOTFLAG_OFFSET, (UINT8)Next);
  }
  gRT->ResetSystem (EfiResetCold, EFI_SUCCESS, 0, NULL);
}
STATIC VOID ShengRequestFastboot (VOID) {
  UINT32 Owner = 0; INTN Apid = SpmiFindApid (PIANO_BOOTFLAG_PPID, &Owner); UINT8 Old = 0;
  if (Apid >= 0 && Owner == 0 && SpmiRead8 (Apid, 0x48u, &Old) == 0)
    (VOID)SpmiWrite8 (Apid, Owner, 0x48u, (UINT8)((Old & 1u) | (0x02u << 1)));
  gRT->ResetSystem (EfiResetCold, EFI_SUCCESS, 0, NULL);
}

STATIC
EFI_STATUS
RunAction ("""

assert "STATIC\nEFI_STATUS\nRunAction (" in s, "RunAction signature not found"
s = s.replace("STATIC\nEFI_STATUS\nRunAction (", spmi_helpers, 1)

old_switch = (
    "    case UniXNUActionExit:\n"
    "      UniXNULog (\"action: exit\");\n"
    "      return EFI_SUCCESS;\n"
    "    default:"
)
new_switch = (
    "    case UniXNUActionExit:\n"
    "      UniXNULog (\"action: exit\");\n"
    "      return EFI_SUCCESS;\n"
    "    case UniXNUActionAndroid:\n"
    "      UniXNULog (\"action: android\");\n"
    "      ShengRequestAndroidOnce ();\n"
    "      break;\n"
    "    case UniXNUActionFastboot:\n"
    "      UniXNULog (\"action: fastboot\");\n"
    "      ShengRequestFastboot ();\n"
    "      break;\n"
    "    default:"
)
assert old_switch in s, "Boot.c switch not found"
boot.write_text(s.replace(old_switch, new_switch, 1))
print("4. Patched UniXNULib -> android & fastboot actions")

# 5. build-xnu-4k-baseline.sh: ensure -mcpu=apple-a12 so Apple Clang (Xcode 26.3) defines __ARM_ARCH_8_2__ (OS_ATOMIC_USE_LLSC=0)
bx_targets = [BASE / "UniXNU/scripts/build-xnu-4k-baseline.sh"] + list(BASE.glob("UniXNU/out/**/build-xnu-4k-baseline.sh"))
for bx in bx_targets:
    if bx.is_file():
        s = bx.read_text()
        old_bx = 'EXTRA_CFLAGS="$EXTRA_CFLAGS -DXNU_BOOT_PROGRESS=$BOOT_PROGRESS"'
        new_bx = 'EXTRA_CFLAGS="$EXTRA_CFLAGS -DXNU_BOOT_PROGRESS=$BOOT_PROGRESS -mcpu=apple-a12 -U__ARM_ARCH_8_2__ -D__ARM_ARCH_8_2__=1"'
        if old_bx in s:
            bx.write_text(s.replace(old_bx, new_bx, 1))
            print(f"5. Patched {bx.relative_to(BASE)} -> -mcpu=apple-a12 -D__ARM_ARCH_8_2__=1")

for md in BASE.glob("UniXNU/out/**/makedefs/MakeInc.def"):
    if md.is_file():
        s = md.read_text()
        old_md = "MACHINE_FLAGS_ARM64_BCM2837 = -DARM64_BOARD_CONFIG_BCM2837\n"
        new_md = "MACHINE_FLAGS_ARM64_BCM2837 = -DARM64_BOARD_CONFIG_BCM2837 -mcpu=apple-a12 -U__ARM_ARCH_8_2__ -D__ARM_ARCH_8_2__=1\n"
        if old_md in s:
            md.write_text(s.replace(old_md, new_md, 1))
            print(f"5b. Patched {md.relative_to(BASE)} -> -mcpu=apple-a12")

# 6. Xcode 26.3 (macos-15-intel) rejects -Wno-unnecessary-virtual-specifier under -Werror; swap for -Wno-unknown-warning-option
w_count = 0
for root_name in ("UniXNU", "device"):
    root_dir = BASE / root_name
    if not root_dir.is_dir():
        continue
    for p in root_dir.rglob("*"):
        if ".git" in p.parts or not p.is_file() or p.suffix not in (".py", ".sh"):
            continue
        try:
            txt = p.read_text()
        except UnicodeDecodeError:
            continue
        if "-Wno-unnecessary-virtual-specifier" in txt:
            p.write_text(txt.replace("-Wno-unnecessary-virtual-specifier", "-Wno-unknown-warning-option"))
            w_count += 1
print(f"6. Replaced -Wno-unnecessary-virtual-specifier in {w_count} scripts")

# 7. Skip optional entry probe / panic screen patch in payload.py (hardcoded cave VAs assume Xcode 26.6 layout)
for pl in [BASE / "UniXNU/scripts/unixnu/payload.py"] + list(BASE.glob("UniXNU/out/**/unixnu/payload.py")):
    if pl.is_file():
        s = pl.read_text()
        old_pl = "if spec.get('panic_screen') or spec.get('entry_probe_reset_delay'):"
        new_pl = "if False and (spec.get('panic_screen') or spec.get('entry_probe_reset_delay')):"
        if old_pl in s:
            pl.write_text(s.replace(old_pl, new_pl, 1))
            print(f"7. Skipped optional entry probe in {pl.relative_to(BASE)}")
