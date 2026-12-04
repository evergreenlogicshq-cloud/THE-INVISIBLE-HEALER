"""Phase 16 - Formulation schema validation tests."""

import uuid
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.medical_concepts.catalog_entities.formulations import (
    FormulationCreate,
    FormulationUpdate,
    ProductIngredientWrite,
)


def ingredient_data(**overrides):
    data = {
        "ingredient_id": uuid.uuid4(),
        "amount": "125.123456",
        "unit": "mg",
        "ingredient_role": "medicinal",
    }

    data.update(overrides)

    return data


def formulation_data(**overrides):
    data = {
        "serving_amount": "1",
        "serving_unit": "capsule",
        "serving_basis": "Per capsule",
        "source_reference": "Synthetic formulation source",
        "ingredients": [ingredient_data()],
    }

    data.update(overrides)

    return data


def test_exact_decimal_amount():
    ingredient = ProductIngredientWrite(**ingredient_data())

    assert isinstance(
        ingredient.amount,
        Decimal,
    )

    assert ingredient.amount == Decimal("125.123456")


def test_unknown_ingredient_amount():
    ingredient = ProductIngredientWrite(
        **ingredient_data(
            amount=None,
            unit=None,
        )
    )

    assert ingredient.amount is None
    assert ingredient.unit is None


@pytest.mark.parametrize(
    "amount",
    [
        "0",
        "-10",
        "NaN",
        "Infinity",
        "0.1234567",
        1.25,
    ],
)
def test_invalid_ingredient_amount(amount):
    with pytest.raises(ValidationError):
        ProductIngredientWrite(
            **ingredient_data(
                amount=amount,
            )
        )


@pytest.mark.parametrize(
    ("amount", "unit"),
    [
        ("100", None),
        (None, "mg"),
    ],
)
def test_incomplete_dosage(amount, unit):
    with pytest.raises(ValidationError):
        ProductIngredientWrite(
            **ingredient_data(
                amount=amount,
                unit=unit,
            )
        )


@pytest.mark.parametrize(
    "unit",
    [
        "invalid",
        "MG",
        "pounds",
    ],
)
def test_invalid_unit(unit):
    with pytest.raises(ValidationError):
        ProductIngredientWrite(**ingredient_data(unit=unit))


def test_duplicate_ingredients_rejected():
    item = ingredient_data()

    with pytest.raises(ValidationError):
        FormulationCreate(
            **formulation_data(
                ingredients=[item, item],
            )
        )


def test_serving_basis_required():
    with pytest.raises(ValidationError):
        FormulationCreate(
            **formulation_data(
                serving_basis="",
            )
        )


def test_invalid_serving_unit():
    with pytest.raises(ValidationError):
        FormulationCreate(
            **formulation_data(
                serving_unit="invalid",
            )
        )


def test_valid_formulation():
    formulation = FormulationCreate(**formulation_data())

    assert formulation.serving_amount == Decimal(1)

    assert formulation.serving_unit == "capsule"

    assert len(formulation.ingredients) == 1


def test_decimal_json_serialization():
    ingredient = ProductIngredientWrite(**ingredient_data())

    result = ingredient.model_dump(mode="json")

    assert result["amount"] == "125.123456"


def test_update_requires_revision():
    with pytest.raises(ValidationError):
        FormulationUpdate(**formulation_data())


def test_unknown_amount_is_not_reference_amount():
    ingredient = ProductIngredientWrite(
        **ingredient_data(
            amount=None,
            unit=None,
        )
    )

    result = ingredient.model_dump(mode="json")

    assert result["amount"] is None
    assert result["unit"] is None


def test_extra_fields_rejected():
    with pytest.raises(ValidationError):
        FormulationCreate(
            **formulation_data(
                status="approved",
            )
        )
