package com.hopeful117.devlogai.installationsetting;

/**
 * @param value         allowance in force, or null when the configured default is unusable
 * @param source        STORED or CONFIGURED
 * @param operator      the caller may change it directly and read its history
 * @param clientChange  the caller may change it after a confirmation shown in its client
 */
public record AllowanceView(Integer value, String source, boolean operator, boolean clientChange,
                            int minimum, int maximum) { }
