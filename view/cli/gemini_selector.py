import google.generativeai as genai

def list_available_models():
    """List all available Gemini models"""
    try:
        models = genai.list_models()
        available_models = []

        print("\nAvailable Gemini models:")
        print("-" * 30)

        for i, model in enumerate(models, 1):
            model_name = model.name.replace('models/', '')
            available_models.append(model_name)
            print(f"{i}. {model_name}")

        return available_models
    except Exception as e:
        print(f"Error listing models: {e}")
        return []

def choose_model(available_models):
    """Let user choose a model from the available list"""
    while True:
        try:
            choice = input(f"\nSelect a model (1-{len(available_models)}): ")
            index = int(choice) - 1

            if 0 <= index < len(available_models):
                selected_model = available_models[index]
                print(f"Selected model: {selected_model}")
                return selected_model
            else:
                print("Invalid choice. Please try again.")

        except ValueError:
            print("Please enter a valid number.")
        except KeyboardInterrupt:
            print("\nExiting...")
            return None