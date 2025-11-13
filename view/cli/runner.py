import os;
import google.generativeai as genai

import view.cli.importer as importer
import view.cli.reporter as reporter
import view.cli.router as router
import view.cli.gemini_selector as gemini_selector

def runner():
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("Error: GEMINI_API_KEY environment variable not set")
        return

    genai.configure(api_key=api_key)

    available_models = gemini_selector.list_available_models()
    selected_model = gemini_selector.choose_model(available_models)

    values = importer.prompt_import_data(selected_model)
    print("\n".join([str(v) for v in values]))
    routed_values = router.prompt_llm_router(values, selected_model)

    reporter.prompt_generate_report(values + routed_values, selected_model)