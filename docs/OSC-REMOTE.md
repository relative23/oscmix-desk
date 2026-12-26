# OSC remote control

A tablet with a control surface such as TouchOSC, or a program of your own, can work the
mixer over the network while the service runs. The addresses are those of
[oscmix](https://github.com/michaelforney/oscmix), so a layout made for it keeps working.
It is off until you turn it on, in the desktop app or in `routing.conf`.

## Turn it on

In the desktop app, open `Desk` → `Desk settings…` → `Remote control`, switch it on, name the
clients, press `Save` and then `Reload service`. The form writes the section below into
`routing.conf`, and what stands there already is shown in the form.

In the file, for a program on this computer, two lines in `~/.config/oscmix/routing.conf` are enough:

```ini
[remote]
enabled = true
```

The service then takes OSC at `127.0.0.1:7222` and reports to `127.0.0.1:8222`, the ports
oscmix uses. For a tablet, name its address and let the service listen beyond this
computer:

```ini
[remote]
enabled = true
listen = 0.0.0.0
clients = 192.168.1.20
```

Then reload the service, which opens, moves or closes the port without a restart:

```sh
systemctl --user reload oscmix.service
journalctl --user -u oscmix.service -n 20    # "remote: taking OSC at ..."
```

On the tablet, enter this computer's address as the host, 7222 as the port to send to and
8222 as the port to receive at. Give the tablet a fixed address in your router, since the
service knows it by that. If a firewall runs here, open UDP port 7222 for the tablet alone,
for example with `sudo ufw allow from 192.168.1.20 to any port 7222 proto udp`.

In TouchOSC these belong into `Connections` (the chain link in the toolbar), tab `OSC`:
tick `Connection 1`, choose `UDP`, and enter host, send port and receive port. The editor
network, which asks for an address too, is another thing. Give every control of a layout one
message for one channel. A control with a second message sends that one whenever a report
moves it, so a read of the interface would write to the second channel.

| Option | Meaning | Default |
| --- | --- | --- |
| `enabled` | `true` opens the port. The section needs this line as soon as it has another. | |
| `listen` | The address of this computer to listen at, with a port if it is not 7222. `0.0.0.0` stands for all of them. | `127.0.0.1:7222` |
| `clients` | One to eight addresses, separated by commas, each with a port if it is not 8222. Commands are taken from these addresses alone, and every report goes to each. | `127.0.0.1:8222` |
| `phantom` | `true` lets a client switch 48 V. | `false` |
| `meters` | `false` leaves out the level meters, several hundred messages a second. | `true` |

Addresses are numeric IPv4. A profile inherits the section and may not set it.
`oscmix-session --status` shows the settings in effect.

## Who can work the mixer

OSC over UDP has no login and no encryption. Anyone who can send from a client's address,
or pretend to on the same network, can move your faders. Use it on a network you trust, never
through a router's port forwarding.

A client can do what a hand at the mixer can, within these limits:

- A value outside its register's range is refused, not cut to fit: a fader scaled 0 to 127
  sends nothing instead of full volume. A level below −65 dB is silence.
- 48 V is refused unless `phantom = true`. The desktop app asks before it switches phantom
  power, and a client cannot be asked. Check what is plugged in before you allow it.
- The clock and the hardware options stay with `routing.conf`, and a recording is deleted
  in the desktop app only.

What is refused is in the journal once per address and client, with the reason.

## Addresses

`N` is a channel from 1 to 20 on the UCX II. A switch takes 0 or 1. Whole numbers may
arrive as floats, as most control surfaces send them, and `T` and `F` count as 1 and 0.

| Address | Value |
| --- | --- |
| `/output/N/volume` | level, −65 to 6 dB |
| `/output/N/mute`, `/input/N/mute`, `/playback/N/mute` | switch |
| `/output/N/pan` | −100 to 100 |
| `/output/N/phase`, `/input/N/phase` | switch |
| `/output/N/stereo`, `/input/N/stereo`, `/playback/N/stereo` | switch; links the odd channel with the next |
| `/output/N/fx`, `/input/N/fx` | FX return and send, −65 to 0 dB |
| `/output/N/reflevel` | `+4dBu`, `+13dBu`, `+19dBu`, or 0 to 2 |
| `/output/N/crossfeed` | 0 to 5 |
| `/output/N/volumecal` | −24 to 3 dB |
| `/output/N/loopback` | switch |
| `/input/N/gain` | 0 to 75 dB on inputs 1 and 2, 0 to 24 dB on 3 to 8 |
| `/input/N/autoset`, `/input/N/hi-z`, `/input/N/msproc` | switch |
| `/input/N/reflevel` | `+13dBu`, `+19dBu`, or 0 and 1 |
| `/input/N/48v` | switch, with `phantom = true` |
| `/input/N/name`, `/output/N/name` | text of 1 to 11 plain ASCII characters |
| `/mix/N/input/N`, `/mix/N/playback/N` | the send to the first output from the second channel: level, −65 to 6 dB, and optionally pan, −100 to 100. Without it a send keeps its pan, and a silent one starts in the middle |
| `/input/N/eq`, `/input/N/lowcut`, `/input/N/dynamics`, `/input/N/autolevel` | switch; below each its values, such as `/input/N/eq/band1gain` |
| `/output/N/eq`, `/output/N/lowcut`, `/output/N/dynamics`, `/output/N/autolevel` | as for an input |
| `/output/N/roomeq` | switch; below it nine bands and `delay` |
| `/reverb`, `/echo` | switch; below each its values, such as `/reverb/time` |
| `/controlroom/mainout` | `1/2` to `19/20`, `None`, or the number oscmix gives them |
| `/controlroom/dim`, `/controlroom/mainmono`, `/controlroom/muteenable` | switch |
| `/controlroom/dimreduction`, `/controlroom/recallvolume` | −65 to 0 dB |
| `/input/N/record`, `/output/N/record` | switch; marks a channel for the recorder |
| `/input/N/playchan`, `/output/N/playchan` | the track of a take the recorder plays on the channel, 1 to 60, or 0 for none; a linked pair holds one value and plays that track and the next |
| `/durec/play`, `/durec/stop`, `/durec/record` | a key: acts without a value or with 1, not with 0 |
| `/durec/file` | the number of the file to choose |
| `/refresh` | a key; reads the whole interface again, at most every ten seconds |

The remaining values and their ranges are in the
[register table](../src/oscmix_desk/devices.py). How stereo links and the matrix work
together is in the [protocol guide](OSC-PROTOCOL.md).

## What a client hears

Every client gets what the interface reports: everything after the service has connected,
after each desk operation and after `/refresh`, and between them the meters, changes at the
front panel and link changes. The messages come in bundles of at most 1400 bytes.

If two outputs are linked, the interface moves the other one of the pair itself and reports
it: a fader for either moves both on the tablet.

The interface does not report a value that a program set. A client's value is therefore
passed to the other clients from here, but two gaps remain:

- The desktop app shows a client's change after its next read (F5), and a client hears of
  the app's changes after `/refresh`. The names, loopback and the playback mix are in no
  read: the service notes what a client set there, so the app, `--capture` and
  `--dump-config --include-written` know it, but `/refresh` does not bring them to a client.
- What the desk pins comes back at the next reload or resume, as it does after a change in
  the app ([pin and remember](../README.md#who-wins-pin-and-remember)).

While a desk operation has the interface, a client's values wait and only the last one per
address goes out afterwards. The recorder's keys do not wait: they are dropped.

## What was tried

On 2026-12-23 plain OSC packets from this computer were taken to the patched backend with
simulated MIDI: values, refusals, reports, 48 V, a desk operation in between and `/refresh`
(`tests/backend_remote.py`).

On 2026-12-24 an iPad with TouchOSC worked outputs ADAT 7/8 of a UCX II over Wi-Fi, with up
to 56 values a second for one channel: volume, mute, phase, the equalizer's switch and a
band's gain, and `/refresh`. The values arrived at those two outputs alone and none was
refused. After they were set back, all 2241 values the interface reports were as before.
