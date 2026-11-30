{#- Fails for every row where the business rule `expression` is not true,
    e.g. "abs(net_sales - (gross_sales - discount)) <= 0.01". -#}
{% test expression_is_true(model, expression, column_name=None) %}
select * from {{ model }} where not ({{ expression }})
{% endtest %}
