
# Rice Doctor - Karnataka Agricultural Advisory Engine
# Initial pilot: Udupi District

REGION = {
    "state": "Karnataka",
    "district": "Udupi",
    "villages": [
        "Pulip",
        "Kapu",
        "Hiriyadka",
        "Bantakal",
        "Other"
    ]
}

SUPPORTED_DISEASES = {
    "Healthy": "Healthy Rice Leaf",
    "bacterial_leaf_blight": "Bacterial Leaf Blight",
    "brown_spot": "Brown Spot",
    "leaf_blast": "Leaf Blast",
    "leaf_scald": "Leaf Scald",
    "narrow_brown_spot": "Narrow Brown Spot",
    "neck_blast": "Neck Blast",
    "rice_hispa": "Rice Hispa",
    "sheath_blight": "Sheath Blight",
    "tungro": "Rice Tungro"
}


def get_advisory(disease):
    """Return the initial farmer advisory for a detected class."""

    if disease not in SUPPORTED_DISEASES:
        return {
            "status": "unknown",
            "message": "Disease category not supported."
        }

    disease_name = SUPPORTED_DISEASES[disease]

    if disease == "Healthy":
        return {
            "status": "healthy",
            "disease": disease_name,
            "message": "No supported rice leaf disease was detected.",
            "next_steps": [
                "Continue regular crop monitoring.",
                "Use balanced, soil-test-based fertilizer.",
                "Check the field regularly for new symptoms."
            ]
        }

    return {
        "status": "advisory_pending",
        "disease": disease_name,
        "region": REGION,
        "message": (
            f"The AI detected {disease_name}. "
            "This is an image-based prediction, not a confirmed "
            "field diagnosis."
        ),
        "next_steps": [
            "Inspect more leaves and plants in the affected field.",
            "Take clear photos of the affected area.",
            "Record the crop growth stage and affected field area.",
            "Consult the local Raitha Samparka Kendra "
            "before applying pesticides or fertilizers."
        ],
        "treatment": {
            "status": "requires_verified_recommendation",
            "medicine": None,
            "fertilizer": None,
            "estimated_cost_per_acre": None,
            "message": (
                "Treatment and cost recommendations will be added "
                "after local verification for Udupi."
            )
        },
        "language_support": ["English", "Kannada"]
    }
