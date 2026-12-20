"""Import UTF-8 CSV with sku,name,category_id,price,description columns."""

import argparse
import csv

from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from api.schemas.product import ProductCreate
from core.models import Category, Product
from core.models.db_helper import db_helper


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file")
    args = parser.parse_args()
    engine = create_engine(db_helper.engine.url)
    accepted = rejected = 0
    try:
        with open(args.file, encoding="utf-8-sig", newline="") as stream, Session(engine) as session:
            rows = csv.DictReader(stream)
            if not {"sku", "name", "category_id", "price"}.issubset(rows.fieldnames or []):
                parser.error("Нужны столбцы sku, name, category_id, price")
            for row in rows:
                try:
                    product = ProductCreate.model_validate(row)
                    with session.begin_nested():
                        if session.get(Category, product.category_id) is None:
                            raise ValueError("Категория не существует")
                        session.add(Product(**product.model_dump()))
                        session.flush()
                    accepted += 1
                except ValidationError as error:
                    rejected += 1
                    for issue in error.errors(include_input=False, include_context=False):
                        print(f"Строка {rows.line_num}, {issue['loc']}: {issue['msg']}")
                except IntegrityError as error:
                    rejected += 1
                    print(f"Строка {rows.line_num}: нарушено ограничение {error.orig.diag.constraint_name}")
                except ValueError as error:
                    rejected += 1
                    print(f"Строка {rows.line_num}: {error}")
            session.commit()
    finally:
        engine.dispose()

    print(f"Загружено: {accepted}. Отклонено: {rejected}.")
    if rejected:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
