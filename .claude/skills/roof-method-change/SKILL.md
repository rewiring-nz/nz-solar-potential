---
name: roof-method-change
description: The loop for changing how the NZ solar map reads roofs (outlines, faces, ridges, obstructions, panel placement). Start on three houses, then the 100-roof ledger, then a blind review, then the held-back roofs. Use before proposing, testing or shipping any change to roof geometry or panel layout.
---

# Changing the roof method

The target is automatic output equal to the owner's hand markup, on roofs
the method has never seen. Aggregate scores over dozens of roofs hid
fundamental faults, such as markup in the photo frame against a build in
the LiDAR frame up to 2 m apart. So a change is proved small first, then
widened.

## Priorities

Outline and roof faces/lines first, panel placement second, obstructions
after. A low score on one measure does not make that measure the next
thing to fix. A good roof shape on a good outline decides whether a layout
is usable at all.

## The loop

1. **Three houses.** Pick about 3 homes (not commercial, never from the
   holdout). Look at each with markup, LiDAR and 3D side by side. Fix
   what is wrong in **general** terms: no special cases by building id.
   Repeat until all three are right.
2. **The 100 development roofs.** `tools/roof_ledger.py round <label> <maps dir>`
   scores each roof as right or wrong on outline, lines and faces against
   the markup, within 0.5 m. `tools/roof_ledger.py diff <a> <b>` lists the
   roofs that changed state. No roof may regress. Each roof is read by a
   model that did not train on it (five folds, `data/line_set/folds.json`,
   which is on the VM and not in Git).
3. **Measure finely.** Compare roof by roof on continuous measures (face
   IoU, line F, merged, split or shifted faces) with a paired test, by roof
   class. A change of 3 roofs in 35 is noise. Try changes together as well
   as singly. Before a sweep, work out from the failures what information
   is missing.
4. **Blind review** (skill `blind-review`). The ledger's rules are an
   agent's rules. Send a small blind set, including roofs your measure
   dropped, and check the measure against the verdicts.
5. **Held-back roofs.** Score the 30 in `data/roof_set.json` `holdout`
   once, at the end. A fix that helps the 100 and not the 30 fitted the
   100.

Before a full build, also run the build's own code on a sample with the
change off and on (`tools/layout_ab.py`, each change behind a `SOLAR_*`
switch) and score both with `tools/layout_health.py`.

## Rules

- Hand-drawn markup always wins over fitted geometry.
- Judge by renders and against the markup, never by panel or face counts.
  Fewer panels can be the build correctly avoiding rooftop plant.
- The shipped method must cost close to nothing per roof: LiDAR, photo and
  a local model. The paid photo reader (`src/vision_roof.py`, about
  US$0.175 a roof) is for small batches of training labels and evaluation
  only. When comparing methods, state the cost per roof at national scale.
- District builds run on the build VM, never on a laptop. Small samples
  (a few roofs, one pilot region) can run locally.
