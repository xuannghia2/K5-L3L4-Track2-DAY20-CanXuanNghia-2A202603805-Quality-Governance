from lib.db import STATUSES


def check(rows):
    """Run Q03–Q05 through a real GX pandas Checkpoint, including original amount types."""
    import great_expectations as gx
    import pandas as pd
    columns = ["order_id", "source_seq", "customer_id", "amount_vnd", "status"]
    frame = pd.DataFrame(rows).reindex(columns=columns)
    # Materialize original-type validity before pandas can coerce ints, strings, floats or booleans.
    frame["amount_valid"] = [type(r.get("amount_vnd")) is int and r["amount_vnd"] >= 0 for r in rows]
    frame["customer_present"] = [isinstance(r.get("customer_id"), str) and bool(r["customer_id"].strip()) for r in rows]
    context = gx.get_context(mode="ephemeral")
    source = context.data_sources.add_pandas(name="orders")
    asset = source.add_dataframe_asset(name="orders_batch")
    batch = asset.add_batch_definition_whole_dataframe("whole_batch")
    suite = context.suites.add(gx.ExpectationSuite(name="q03_q05"))
    suite.add_expectation(gx.expectations.ExpectColumnValuesToBeInSet(column="customer_present", value_set=[True]))
    suite.add_expectation(gx.expectations.ExpectColumnValuesToBeInSet(column="amount_valid", value_set=[True]))
    suite.add_expectation(gx.expectations.ExpectColumnValuesToBeInSet(column="status", value_set=list(STATUSES)))
    suite.add_expectation(gx.expectations.ExpectColumnValuesToNotBeNull(column="status"))
    suite.add_expectation(gx.expectations.ExpectCompoundColumnsToBeUnique(column_list=["order_id", "source_seq"]))
    validation = context.validation_definitions.add(gx.ValidationDefinition(name="orders_validation", data=batch, suite=suite))
    checkpoint = context.checkpoints.add(gx.Checkpoint(name="orders_checkpoint", validation_definitions=[validation]))
    return bool(checkpoint.run(batch_parameters={"dataframe": frame}).success)
