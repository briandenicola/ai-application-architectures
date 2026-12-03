resource "azapi_resource" "nemotron_managed_compute" {
  type                      = "Microsoft.CognitiveServices/accounts/managedComputeDeployments@2026-05-15-preview"
  name                      = "nvidia--nvidia-nemotron-3-nano-30b-a3b-fp8"
  parent_id                 = azapi_resource.ai_foundry.id
  schema_validation_enabled = false

  body = {
    sku = {
      name     = "GlobalManagedCompute"
      capacity = 1
    }
    properties = {
      acceleratorType    = "H100_80GB"
      deploymentTemplate = "azureml://registries/azure-huggingface/deploymenttemplates/nvidia--nvidia-nemotron-3-nano-30b-a3b-fp8--256k-nvidia-h100/labels/latest"
      model              = "azureml://registries/azure-huggingface/models/nvidia--nvidia-nemotron-3-nano-30b-a3b-fp8/versions/3"
    }
  }

  response_export_values = ["*"]

  timeouts {
    create = "60m"
    update = "60m"
    delete = "60m"
  }
}