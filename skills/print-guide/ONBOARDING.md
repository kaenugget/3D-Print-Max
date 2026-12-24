# A new spool

Start with the spool label, the printer and the job. Identify brand, product, physical colour, lot, label temperature range, nozzle, plate and feed path. Read a supplied label photo if legible. Ask about missing details together. Check the maker's instructions for drying, plate preparation and feeder compatibility. Treat popping, steam or sudden stringing as reasons to investigate moisture before tuning. A wet-spool workaround belongs in its history.

## Prepare a test folder

From the full checkout, substitute the real identifiers. The example describes a fictional dry roll. Use a unique name per roll. Quote colour codes so the shell keeps the hash.

```sh
./printmax onboard --spool berry-01 --brand Example --material pla \
  --colour '#C91574' --printer Desk --model A1 --nozzle 0.4 --slot A2 \
  --condition dry --range 200 230 --setup "textured PEI, stock nozzle" \
  --mode cosmetic --out berry-tests
```

Omit `--out` for a plan without model files. The local passport is saved in either case. The sample packet requires the full checkout or an archive containing the examples. Use a fresh output directory. Keep the packet private because plan.json includes printer and profile details. Import only the current test. Parts can share an origin. Arrange mechanical parts individually. For verified-colour, keep the assembly aligned and check both colour assignments.

Choose [your printer and nozzle](PRINTERS.md). For other setups, the kit adapts the first-layer square, stepped swatch and two-part colour test to the installed process. Import the two colour STLs together and preserve their shared coordinates. Without a matching process those layer-dependent samples stay pending. Re-slice on the selected printer to get estimates. Use `printmax settings` for supported product names. Read the installed preset and factory reference separately. Review any holds before proceeding. Use `--confirm` only for an owner-confirmed exact installed preset. Verify brand, variant and physical spool even with a matching slot. Never use generic TPU feeder advice for a different flexible product.

| Mode | Choose it for |
|---|---|
| quick | Familiar roll. Check first-layer lines and corners |
| standard | New brand. Temperature, dynamics, flow ratio, surface and strings |
| precision | Mating parts. Check extrusion, first-layer spread on an open frame, sliding fit and a nominal 6 mm pocket |
| cosmetic | Coasters and gifts. Compare lettering width, opacity, curved surfaces, seams, ironing, texture and support release on an open ledge and in a recess |
| performance | Speed limits, bridging and unsupported slopes |
| full | The combined standard, performance, precision and cosmetic checks |

For a specific issue, pick the [smallest relevant sample](PLANNING.md#choose-the-first-sample) from the packet. There is no need to print the full set. TPU plans add a recovery strip. Regenerate the fit gauge for the actual hardware. Confirm that the test matches the finished part's walls and stiffness. For critical designs test a representative section of the original part as well.

## Guide one test at a time

1. Review `next_test`, previous failures and any `holds`. Start with a clean, compatible plate. Inspect the first layer before diagnosing flow. The reference costs come from standalone offline slices. Use the actual Studio plate estimate and normal print-send checks before every print. Onboarding alone authorizes no printer action.
2. For a slicer step, check which routines the installed printer and slicer offer. Use Studio's supported Flow Dynamics or Flow Rate calibration, or a [slicer calibration routine](https://www.orcaslicer.com/wiki/index.html) for a programmed tower or sweep. Check the variable in Preview at each band. A fixed STL alone makes no temperature or flow changes. Stay within the product and machine limits. Do not assume automatic pressure compensation saved a K value. If a control is unavailable, report that step as pending. Never bypass print-send approval through a calibration dialog.
3. For samples, compare one variable at a time. Use the returned model instructions. The swatch shows translucency in free space. The colour kit checks solid artwork over a real backing. For supports compare release effort and surface damage. Check the printed bridge underside against the 5, 10, 15 and 20 mm spans.
4. For photo review, request a clear top, side and underside where relevant, plus the orientation or patch labels. Compare with Preview. Describe visible gaps, sag or strings and flag uncertainty. Ask the owner about feel, force, retention, layer bonding or measured dimensions. A camera or successful send cannot establish those results.
5. Record the cooled result. Pass a final ratio such as 0.98 only after measurement, never a patch offset. Native temperature uses °C, max-flow uses mm³/s and dynamics uses the measured K. A failed or mixed result remains visible. For a matched single-material Bambu plate, attach `--slice` and optionally `--plate` to retain its digest and settings. This checks metadata and does not prove that a particular test geometry or physical spool was used.

```sh
./printmax filament list
./printmax filament show berry-01
./printmax filament record berry-01 swatch mixed --note "Backing visible at 0.4 mm"
./printmax filament record berry-01 flow-ratio pass --value 0.98 --note "Smoothest confirmed patch"
```

Run onboard again for a changed setup or a new packet. Use the same details when resuming. The next packet omits observed passes in matching dry conditions. A changed profile, maintenance event or setup can make earlier records historical. Retest dependent parts after adjusting a setting. Keep the same brand, product and colour for a given roll. Change the setup description after an unlogged hardware change.

The local record lives in spools.json under the Print Max home. Owner-reported calibration values are review notes. For an approved cosmetic test, [remember a finish](FINISHING.md#remember-a-finish) to try it in a new offline mesh copy. They never change Studio, saved mapping preferences or a printer. After reviewing the measured values, create a separate named user preset in Studio, verify its effective settings and repeat a representative print. Never edit a factory preset or treat a new preset as a proven match.
