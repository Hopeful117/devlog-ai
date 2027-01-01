package com.hopeful117.devlogai.installationsetting;

public class AllowanceForbiddenException extends RuntimeException {
    public AllowanceForbiddenException() {
        super("Only the installation operator may do this.");
    }
}
