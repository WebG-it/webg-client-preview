<?php

/**
 * @package     com_webgclientpreview
 * @copyright   (C) 2026 Marco Galassi / WebG
 * @license     GNU General Public License version 2 or later
 */

namespace WebG\Component\Webgclientpreview\Administrator\Rule;

\defined('_JEXEC') or die;

use Joomla\CMS\Form\Form;
use Joomla\CMS\Form\FormRule;
use Joomla\Registry\Registry;
use WebG\Component\Webgclientpreview\Administrator\Service\ApprovalStore;

/** The sender of the notification mails: empty, or an address of the strict shape of ApprovalStore::validSenderEmail(). */
class SenderEmailRule extends FormRule
{
    public function test(\SimpleXMLElement $element, $value, $group = null, ?Registry $input = null, ?Form $form = null)
    {
        $value = trim((string) $value);

        return $value === '' || ApprovalStore::validSenderEmail($value);
    }
}
