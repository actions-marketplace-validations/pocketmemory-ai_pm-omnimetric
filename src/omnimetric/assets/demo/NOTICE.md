# Work cell example — sources and licenses

- Robot arm: Universal Robots UR10e, from MuJoCo Menagerie (`universal_robots_ur10e`), https://github.com/google-deepmind/mujoco_menagerie/tree/main/universal_robots_ur10e. License: BSD-3-Clause, Copyright 2018 ROS Industrial Consortium. Full text: `LICENSE_BSD-3-Clause_UR10e_ROS-Industrial.txt`.
- Gripper: Robotiq 2F-85, from MuJoCo Menagerie (`robotiq_2f85`), https://github.com/google-deepmind/mujoco_menagerie/tree/main/robotiq_2f85. License: BSD-2-Clause, Copyright (c) 2013, ROS-Industrial. Full text: `LICENSE_BSD-2-Clause_Robotiq-2F-85_ROS-Industrial.txt`.
- Work table, jig plate (48 holes), dowel pins, M8 cap screws, workpiece bracket and toggle clamps: made by us for this example.
- What we did: placed the visual meshes of the arm and gripper in one working pose on the table and saved the whole cell as one GLB (`cell_base.glb`, 72 parts, metres). `cell_missing_screw.glb` is the same file with one cap screw (`cap_screw_M8_07`) removed. The defect is ours and deliberate; it says nothing about the quality of the original models.
- `cell_studio_input.glb` and `cell_studio_50pct.glb`: the file given to PM AutoTwin Studio (made by us) and its output with the reduction set to 50%, both exactly as they were: the same 72 parts with half the faces (215,705 to 107,782). `cell_studio_input.glb` is `cell_base.glb` before the `ur10e_cell` root node was added (Z points up). It is the passing example: a model made much lighter that kept what mattered.
- `cell_merged_no_names.glb` is `cell_base.glb` with all 72 parts merged into one unnamed mesh (same faces, same shape). The loss of names and hierarchy is ours and deliberate.
- The names of Universal Robots, Robotiq, ROS-Industrial and their contributors are used here only to credit the sources, not to endorse this example.

Files in this folder (used by `omnimetric --demo`): `original.glb` = `cell_studio_input.glb`, `studio_50pct.glb` = `cell_studio_50pct.glb`, `one_screw_removed.glb` = `cell_missing_screw.glb` without the root node (one cap screw, `cap_screw_M8_07`, removed on purpose).
