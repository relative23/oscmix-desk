# Mixer regression probes

`tests/backend_mixer.py` compiles these against the source directory of the
prepared `OSCMIX_CONTROL_BINARY`, alongside the existing process-level
`backend_control.py` qualification. No hardware is opened.

| Probe | Contract |
| --- | --- |
| playback_mute | Every playback column and linked alias, repeated ON/OFF, zero cells, invalid mappings, unchanged cache and flags after a failed sink. Wire words have an independent parity/scalar decoder. |
| mix_bulk | 67,200 actual callback combinations across input/playback, mono/stereo, mute, width, level and pan; one bounded frame with the complete word sequence. |
| mix_invalid | Invalid coefficient/metadata mappings, non-finite values and capacity are rejected before MIDI/cache mutation. |
| mix_partial | A transport failure may leave hardware partially written. The desired cache never proves device readback or rollback; no retry is implied. |
| pan_restore | Both aliases and every feedback order for the five vectors used by the hardware pilot (acceptance remains separate); tiny-level silence restoration retains the raw -100/+100 pair and returns the complete matrix to zero. |
| mix_geometry | Full prepared `oscmix.c`: independent double-precision matrix/gain/pan/width oracle, silence and exact endpoints, reversed width, DB/PAN floor and quantization, and preservation of global input width at mono outputs. Feedback uses the actual `newmix` callback in every register order. Reports that confirm the cache write nothing back and leave its exact values (patch 0019). |
| mix_phase | Phase as the sign of the mix coefficients through the actual callbacks (patch 0018), and a cell of exactly 0.5 in the x8 form the device reads as +0.5 (patch 0017). |
| durec_files | DURec file list reports through the actual `handleregs` (patch 0020): a count of zero after an index, a negative count and a negative index leave the backend running with a consistent list; reports it survived before keep their effect; a list that cannot grow is kept; `fatal()` prints the error it was called for. |
| durec_refresh | The recorder's state through the actual `handleregs` and `handleosc` (patch 0021): the first report of a DURec register is passed on where it is zero too; a refresh says again what the device has reported and nothing it has not, the file list sixteen files a delivery and 1050 files at most; and the bytes a refresh writes to the device are the twelve of its one word, whatever the recorder's state. Of a backend that can command the recorder a refresh says so first (patch 0022). |
| durec_commands | The recorder's commands through the actual `handleosc` (patch 0022): play, stop and record end as their words of register 0x3E9A, stop as the plain word where the device has reported a state other than recording and as the word that ends a recording otherwise; record writes the host's local time and date to 0x3E08 and 0x3E09 first, or neither where the host cannot tell the time or the device lacks one of the two; delete writes its word to 0x3E9B only for a file of the list the device has reported; a command with an argument it does not take writes nothing; and a refresh says `/durec/commands 1` only for a device that has a register for the commands and one for delete. The words are decoded apart from the backend's encoder. |
| input_range | Addresses past the 20 inputs through the actual `handleosc` (patch 0023) write nothing and leave every flag alone; an input gain goes out in tenths of a decibel within the range of its input, cut to a tenth as before, and one that is no number is refused. |
| mix_after_start | What a backend that has just started writes when the interface tells its mix: every cell that is not silent, since a UCX II that was switched off and on passes nothing on until then; and zero for each cell of an input that was muted before the cell was known, with its level kept for the end of the mute (patch 0024). |
| midi_deadline | Actual complete `main.c` with deterministic clock/write/poll hooks. EINTR, partial progress, EAGAIN, stop and clock failures share an absolute two-second write deadline. |

The hooks replace sinks and system calls, not the mixer callbacks or codecs.
Hardware, DSP-meter and acoustic evidence remain separate. Compiler or prepared
source failures fail qualification rather than skipping these tests.

`readback_freshness.c` exercises the full OSC entry point for all ten linked
playback pairs, including repeated ON and partner OFF. It requires every
native link and input-mix observation to be invalidated while preserving
all desired coefficients, playback observations and unrelated channel bytes.
This checks software observation authority; it does not read a device.
