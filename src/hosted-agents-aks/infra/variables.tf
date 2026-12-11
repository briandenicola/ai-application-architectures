variable "subscription_id" {
  type        = string
  description = "Explicit subscription selected by the operator."
}

variable "location" {
  type        = string
  description = "Operator-selected region supporting BYO-AKS, Kata nodes, and the model."
}

variable "operator_object_id" {
  type        = string
  description = "Object ID from the current Azure CLI access token, not a cached deployer ID."
}

variable "operator_ip" {
  type        = string
  description = "Operator public IPv4 address, restricted to /32 for Kubernetes API access."
}

variable "kubernetes_version" {
  type        = string
  description = "Regionally available AKS version qualified for this preview (1.31+)."
  validation {
    condition     = can(regex("^1\\.(3[1-9]|[4-9][0-9])\\.[0-9]+$", var.kubernetes_version))
    error_message = "Supply an explicit qualified Kubernetes patch version, at least 1.31."
  }
}

variable "system_vm_size" {
  type    = string
  default = "Standard_D4ds_v5"
}

variable "sandbox_vm_size" {
  type    = string
  default = "Standard_D8as_v5"
}

variable "model_name" {
  type        = string
  description = "Tool-capable FoundryChatClient-compatible model; no implicit region/model choice."
}

variable "model_version" {
  type = string
}

variable "model_format" {
  type    = string
  default = "OpenAI"
}

variable "model_sku" {
  type    = string
  default = "GlobalStandard"
}

variable "model_capacity" {
  type    = number
  default = 10
  validation {
    condition     = var.model_capacity >= 1 && floor(var.model_capacity) == var.model_capacity
    error_message = "model_capacity must be a positive integer in model-specific capacity units."
  }
}
