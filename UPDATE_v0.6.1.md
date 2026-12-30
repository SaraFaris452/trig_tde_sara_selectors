# v0.6.1

All four profiles share the PS1 Stack and PS1-PSC lookup. The nearest
stack position supplies the separation and the same object ID supplies
the morphology score. Other matches appear in ps1_neighbours. A 2 arcsec
search radius and a 0.90 point-source review threshold are configurable.
No change to eligibility, score, SDSS target schema or Slurm schedule.

The new tests cover SQL field mapping and binding, missing scores,
crowding, duplicate IDs, conflicting scores, offline replay, failures
and equality of all four target tables with and without PS1.
Verify Utah access, Q3C and the table mapping before deployment.
