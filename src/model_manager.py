"""Helper function to create new model in the same project."""

from speckle_automate import AutomationContext


def get_or_create_extruded_model(automate_context: AutomationContext) -> str:  # noqa: D103
    # get the original model data
    trigger = automate_context.automation_run_data.triggers[0]
    original_model_id = trigger.payload.model_id
    original_model = automate_context.get_model(original_model_id)
    original_model_name = original_model.name

    new_model_name = f"{original_model_name} - extruded"

    # check if model exists
    models = automate_context.speckle_client.model.get_models(
        automate_context.automation_run_data.project_id, models_limit=100
    )

    existing_model = None
    for model in models.items:
        if model.name == new_model_name:
            existing_model = model
            break

    # create if doesn't exist
    if not existing_model:
        new_model = automate_context.create_new_model_in_project(
            model_name=new_model_name,
            model_description=f"Extruded frame meshes from {original_model_name}",
        )
        model_id = new_model.id
    else:
        model_id = existing_model.id

    return model_id
