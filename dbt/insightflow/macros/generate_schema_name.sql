{#- Use the schema names exactly as configured (silver, gold, dq_failures) instead of
    dbt's default "<target>_<custom>" prefixing, so the medallion layers are real schemas. -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name | trim if custom_schema_name else target.schema }}
{%- endmacro %}
