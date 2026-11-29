<div align="center">
  <h1>EntryNav-Apps</h1>
  <p>Engine gauges, a shift light, bootmod3 and MHD controls, and fault codes for BMW iDrive 6.</p>
  <p>
    <a href="https://github.com/CallMeLewis/EntryNav-Apps/releases"><img src="https://img.shields.io/github/v/release/CallMeLewis/EntryNav-Apps?display_name=tag&amp;sort=semver" alt="Latest release"></a>
    <a href="https://github.com/CallMeLewis/EntryNav-Apps/actions/workflows/ci.yml"><img src="https://github.com/CallMeLewis/EntryNav-Apps/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/licence-MIT-blue" alt="Licence: MIT"></a>
  </p>
</div>

EntryNav-Apps adds five apps to BMWs with the **EntryNav2** head unit, the iDrive 6 unit with a 1280×480 screen and
CarPlay over Wi-Fi. They appear under *My Vehicle* in iDrive and talk to the engine through the car's diagnostic
gateway. Each app is its own plugin: install any combination and remove one without touching the others.

| App | What it does |
|---|---|
| [BoostDeck](#boostdeck) | Live boost, AFR, ignition timing, intake air, gearbox, rail pressure, oil pressure and coolant |
| [ShiftDeck](#shiftdeck) | Full-width rev bar with shift lights, and road speed |
| [Bootmod3 Suite](#bootmod3-suite) | Switches bootmod3's four map slots, Active Sound and burbles on a bootmod3 CustomROM |
| [MHD+ Suite](#mhd-suite) | Switches MHD's four maps and Max Cooling on an MHD+ multi-map tune |
| [Engine Fault Codes](#engine-fault-codes) | Reads the engine computer's fault codes with descriptions, and clears them |

These apps are ported from [inotbarnacle's apps](https://github.com/inotbarnacle/ID6_apps_prerelease) for the NBT Evo.
This port runs on the EntryNav2 only. On an NBT Evo, use the originals.

> [!WARNING]
> EntryNav-Apps is experimental, and installing it modifies the head unit's system. Install it with the car parked,
> entirely at your own risk. Bootmod3 Suite writes to the engine computer's memory, and MHD+ Suite sends commands to
> MHD's code in it. The authors accept no responsibility for any damage to your car or loss of its warranty.

## Installing

Install through **[Flare Drive](https://github.com/CallMeLewis/flare-drive-app)** 2.2.0 or later, the companion Android
app. Open *Plugins* and pick an app: Flare Drive downloads a signed release, checks that your car can run it, installs
it and finds the diagnostic gateway. Updates and removal happen there too. See the [CHANGELOG](CHANGELOG.md) for
release notes and [Releases](https://github.com/CallMeLewis/EntryNav-Apps/releases) for every archive and its SHA-256.

To install over SSH by hand or run `setup.sh` directly, see [Installing by hand](docs/INSTALLING.md).

## The apps

### BoostDeck

Shows eight engine readings in two iDrive-style lists, each with a bar along its row, updated about every 35 ms while
open.

- **OPTIONS:** *Gauge color* (one of eight, or Multicolor for a different colour per reading) and *Temperature* (Celsius
  or Fahrenheit).
- The BMW-specific readings come from a 2016 340i with the B58 engine. Other engines may answer fewer of them or scale
  them differently, so check each reading against a logger you trust before relying on it. See the
  [signal table](docs/SIGNALS.md) and [porting to another car](docs/PORTING.md).

### ShiftDeck

Shows a rev bar from 0 to 8,000 rpm with a row of shift lights, plus road speed. Reads engine speed about every 20 ms
and eases between readings, using standard engine speed and road speed that nearly every car reports.

- **OPTIONS:** *Shift light setting* (5,800 to 6,700 rpm) and *Speed* (MPH or km/h).

### Bootmod3 Suite

Switches between bootmod3's four map slots on a bootmod3 CustomROM, marks the active slot and reads back every change.
This app writes to the engine computer's memory.

- **OPTIONS:** *Active Sound* (Off or On, shows whether the engine computer accepted it) and *Burbles* (Off, or
  aggression 4, 8 or 12, written to the ROM's burble table and switch and read back).
- Before writing anything, the app reads bootmod3's CustomROM marker and continues only if it matches one of the 150
  ROMs in [`rust/bm3-maps/src/profiles.rs`](rust/bm3-maps/src/profiles.rs). A stock engine computer, an MHD tune or an
  unlisted ROM shows a message and nothing is written. For MHD, use [MHD+ Suite](#mhd-suite).
- Pick only slots that hold a map for the fuel in the tank. The app cannot tell what each slot contains.
- Some engine computers refuse bootmod3's memory reads with "security access denied". The app cannot work on those cars.
- There is no exhaust flap setting, because bootmod3 sets the flap in each map.

### MHD+ Suite

Switches between MHD's four maps on an MHD+ multi-map tune by sending commands to MHD's code in the engine computer.
Counts a request only when the engine computer echoes it back. An engine computer without an MHD+ multi-map tune refuses
the request, and the app says so.

- **OPTIONS:** *Max Cooling* (Off or On; On needs the engine running).
- MHD has no known way to read the active map back. No tile is marked, and the app reports that the engine computer
  accepted the map, not that the map is active.
- Pick only maps made for the fuel in the tank. The app cannot tell what each map contains.
- The check engine light may flash after a switch. That is MHD confirming the map change.
- There is no exhaust flap setting.
- Commands come from cauliflowermossgrape's Live Adjustments, checked on one MG1 engine computer. Other engine computers
  are untried.

### Engine Fault Codes

Reads the engine computer's fault memory and lists four codes a page as Active, Pending or Stored, with a description
when one is known. Descriptions come from a 340i, so other engines show some codes without text.

- **OPTIONS:** *Next page* (the next four codes) and *Clear engine codes...* (asks first, then clears the fault memory
  and reads it again; use with the ignition on and the engine off).

## Building

To build the plugins, run the tests or publish a release, see [Building and releasing](docs/BUILDING.md).

## Credits and licence

EntryNav-Apps is a port of [ID6_apps_prerelease](https://github.com/inotbarnacle/ID6_apps_prerelease) by inotbarnacle.
Bootmod3 Suite's protocol and ROM profiles come from [cauliflowermossgrape](https://github.com/cauliflowermossgrape)'s
port of BM3 Live by ezl0l, under the MIT licence in [third-party](third-party/cauliflowermossgrape-LICENSE). MHD+
Suite's commands come from the same author's Live Adjustments app, from a1-mapping's captures.

EntryNav-Apps is under the [MIT licence](LICENSE), like the project it comes from, and comes with no warranty.

EntryNav-Apps is an independent project. It is not made or endorsed by BMW, by bootmod3's makers or by MHD's. BMW and
iDrive are trademarks of BMW AG.
