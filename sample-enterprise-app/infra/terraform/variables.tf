variable "region" {
  description = "AWS region for the platform."
  type        = string
  default     = "eu-west-1"
}

variable "environment" {
  description = "Deployment environment (dev, staging, prod)."
  type        = string
  default     = "dev"
}

variable "db_instance_class" {
  description = "Instance class for the primary orders database."
  type        = string
  default     = "db.t3.medium"
}
