resource "random_uuid" "storage" {}

resource "azurerm_storage_account" "sessions" {
  name                            = "${substr(replace(random_uuid.storage.result, "-", ""), 0, 22)}sa"
  resource_group_name             = azurerm_resource_group.this.name
  location                        = local.location
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  account_kind                    = "StorageV2"
  access_tier                     = "Hot"
  min_tls_version                 = "TLS1_2"
  shared_access_key_enabled       = false
  allow_nested_items_to_be_public = false
  is_hns_enabled                  = false
  tags                            = local.tags
}