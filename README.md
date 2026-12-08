# Character Creator

A small Python prototype for creating distinctive characters that follow a fictional world's rules.

## First version

This starter project demonstrates the first useful slice of the workflow:

1. Load a world definition from JSON.
2. Load a character candidate from JSON.
3. Check required fields, forbidden traits, and simple rule conflicts.
4. Save the validation report as JSON.

## Requirements

- Python 3.10 or newer
- No third-party packages for the prototype

## Step 0: define a world's rules

Edit `data/world_rules.json` before generating characters. It is the rulebook for one fictional world:

- `world_name` and `description`: identify the world and give the model context.
- `allowed_traits`: traits the system may freely use.
- `forbidden_traits`: traits that must never appear.
- `required_fields`: information every saved character must contain.
- `conflicts`: pairs of traits that cannot coexist, with a human-readable reason.

Rules should be specific and checkable. Put objective restrictions in these fields. Keep subjective guidance (for example, "the character should feel mysterious") in the description or later writing checklist; code cannot reliably decide that by itself.

Check the rule file on its own with:

```bash
python src/character_creator/cli.py --world data/world_rules.json --check-world
```

The example world is a toy setting. Replace its rules with your group's chosen world before using the tool for the project.

## Data and attribution

The included world and character are original toy examples created for this prototype. Record the source, license, and any transformations for any external dataset, model, or reference material added later.
